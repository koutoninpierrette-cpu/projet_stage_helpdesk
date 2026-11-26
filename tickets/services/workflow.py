"""
Règles métier du cycle de vie d'un ticket.
Toute modification passe par ces fonctions, qui enregistrent l'historique.
"""
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from tickets.models import Intervention, Ticket, compute_priority

User = get_user_model()
S = Ticket.Status

# Transitions autorisées : statut actuel -> statuts possibles
TRANSITIONS = {
    S.NEW: [S.ASSIGNED],
    S.ASSIGNED: [S.IN_PROGRESS, S.WAITING, S.RESOLVED],
    S.IN_PROGRESS: [S.WAITING, S.RESOLVED],
    S.WAITING: [S.IN_PROGRESS, S.RESOLVED],
    S.RESOLVED: [S.CLOSED, S.IN_PROGRESS],  # IN_PROGRESS = réouverture
    S.CLOSED: [],
}


def log(ticket, author, action, old="", new="", comment="", internal=False):
    return Intervention.objects.create(
        ticket=ticket,
        author=author,
        action=action,
        old_value=str(old),
        new_value=str(new),
        comment=comment,
        is_internal=internal,
    )


def can_handle(ticket, user):
    """Vrai si `user` traite le ticket : superviseur ou agent attribué."""
    return user.is_supervisor or (user.is_agent and ticket.agent_id == user.pk)


def allowed_transitions(ticket, user):
    """Statuts vers lesquels `user` peut faire passer le ticket."""
    if can_handle(ticket, user):
        # NEW -> ASSIGNED se fait par attribution, pas par changement de statut.
        return [s for s in TRANSITIONS[ticket.status] if s != S.ASSIGNED]
    # Le demandeur peut seulement valider (fermer) ou rouvrir un ticket résolu.
    if ticket.status == S.RESOLVED and ticket.client_id == user.pk:
        return [S.CLOSED, S.IN_PROGRESS]
    return []


@transaction.atomic
def create_ticket(*, client, title, description, category, impact, urgency, auto_assign=True):
    ticket = Ticket.objects.create(
        client=client,
        title=title,
        description=description,
        category=category,
        impact=impact,
        urgency=urgency,
        priority=compute_priority(impact, urgency),
    )
    log(ticket, client, Intervention.Action.CREATED, new=ticket.get_priority_display())
    if auto_assign:
        agent = pick_agent(ticket)
        if agent:
            assign(ticket, agent, by=None)
    return ticket


def pick_agent(ticket):
    """Attribution automatique : agent compétent ayant le moins de tickets ouverts."""
    agents = User.objects.filter(role=User.Role.AGENT, is_active=True)
    specialists = agents.filter(categories=ticket.category)
    if specialists.exists():
        agents = specialists
    return (
        agents.annotate(
            open_count=Count(
                "tickets_assigned",
                filter=Q(tickets_assigned__status__in=Ticket.OPEN_STATUSES),
            )
        )
        .order_by("open_count", "id")
        .first()
    )


@transaction.atomic
def assign(ticket, agent, by):
    if by is not None and not by.is_supervisor:
        raise PermissionDenied("Seul un superviseur peut attribuer un ticket.")
    if not agent.is_agent:
        raise ValidationError("Le ticket doit être attribué à un agent.")
    if not ticket.is_open:
        raise ValidationError("Impossible d'attribuer un ticket résolu ou fermé.")
    old = ticket.agent
    ticket.agent = agent
    if ticket.status == S.NEW:
        ticket.status = S.ASSIGNED
    ticket.save()
    note = "Attribution automatique" if by is None else ""
    log(ticket, by, Intervention.Action.ASSIGNED, old=old or "—", new=agent, comment=note)
    return ticket


@transaction.atomic
def change_status(ticket, new_status, by, comment=""):
    if new_status not in allowed_transitions(ticket, by):
        raise PermissionDenied(
            f"Passage de « {ticket.get_status_display()} » à "
            f"« {S(new_status).label} » non autorisé."
        )
    return _apply_status(ticket, new_status, by, comment)


def _apply_status(ticket, new_status, by, comment=""):
    """Applique un changement de statut (droits déjà vérifiés) et l'historise."""
    now = timezone.now()
    old_label = ticket.get_status_display()

    # Sortie de pause : on décale les échéances du temps passé en attente.
    if ticket.status == S.WAITING and ticket.paused_at:
        pause = now - ticket.paused_at
        ticket.total_paused += pause
        ticket.response_due += pause
        ticket.resolution_due += pause
        ticket.paused_at = None

    if new_status == S.WAITING:
        ticket.paused_at = now
    if new_status == S.IN_PROGRESS and ticket.status == S.RESOLVED:
        ticket.resolved_at = None  # réouverture
    if new_status == S.RESOLVED:
        ticket.resolved_at = now
    if new_status == S.CLOSED:
        ticket.closed_at = now
    if can_handle(ticket, by) and ticket.first_response_at is None:
        ticket.first_response_at = now

    ticket.status = new_status
    ticket.save()
    log(ticket, by, Intervention.Action.STATUS, old=old_label,
        new=ticket.get_status_display(), comment=comment)
    return ticket


@transaction.atomic
def change_priority(ticket, new_priority, by, comment=""):
    if not can_handle(ticket, by):
        raise PermissionDenied("Seuls l'agent attribué et les superviseurs modifient la priorité.")
    if not ticket.is_open:
        raise ValidationError("Impossible de modifier la priorité d'un ticket résolu ou fermé.")
    if new_priority == ticket.priority:
        return ticket
    old_label = ticket.get_priority_display()
    ticket.priority = new_priority
    ticket.apply_sla()  # recalcul des échéances selon la nouvelle priorité
    ticket.sla_at_risk_notified = False
    ticket.sla_breach_notified = False
    ticket.save()
    log(ticket, by, Intervention.Action.PRIORITY, old=old_label,
        new=ticket.get_priority_display(), comment=comment)
    return ticket


@transaction.atomic
def add_comment(ticket, by, text, internal=False):
    if ticket.status == S.CLOSED:
        raise ValidationError("Ce ticket est fermé : il n'accepte plus de messages.")
    handler = can_handle(ticket, by)
    if not handler:
        if ticket.client_id != by.pk:
            raise PermissionDenied("Vous ne pouvez pas commenter ce ticket.")
        internal = False  # seul le personnel en charge écrit des notes internes
    entry = log(ticket, by, Intervention.Action.COMMENT, comment=text, internal=internal)
    if handler and ticket.first_response_at is None and not internal:
        ticket.first_response_at = timezone.now()
        ticket.save(update_fields=["first_response_at", "updated_at"])
    # La réponse du demandeur relance le traitement (et le chrono SLA).
    if not handler and ticket.status == S.WAITING:
        _apply_status(ticket, S.IN_PROGRESS, by, "Réponse du client : reprise du traitement.")
    return entry
