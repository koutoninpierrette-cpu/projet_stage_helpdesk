"""Surveillance des SLA : à exécuter régulièrement (cron / planificateur)."""
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.utils import timezone

from tickets.models import Intervention, Ticket

from .workflow import log

User = get_user_model()


def _notify(ticket, subject):
    recipients = list(
        User.objects.filter(role=User.Role.SUPERVISOR, is_active=True)
        .exclude(email="")
        .values_list("email", flat=True)
    )
    if ticket.agent and ticket.agent.email:
        recipients.append(ticket.agent.email)
    if recipients:
        send_mail(
            subject,
            f"Ticket {ticket.reference} : {ticket.title}\n"
            f"Priorité : {ticket.get_priority_display()}\n"
            f"Échéance : {timezone.localtime(ticket.resolution_due):%d/%m/%Y %H:%M}",
            None,
            recipients,
            fail_silently=True,
        )


def check_sla():
    """Détecte les tickets à risque ou en dépassement. Retourne (à risque, dépassés)."""
    at_risk, breached = 0, 0
    tickets = Ticket.objects.filter(status__in=Ticket.OPEN_STATUSES, paused_at__isnull=True)
    for ticket in tickets.select_related("agent"):
        state = ticket.sla_state
        if state == "breached" and not ticket.sla_breach_notified:
            ticket.sla_breach_notified = True
            ticket.sla_at_risk_notified = True
            ticket.save(update_fields=["sla_breach_notified", "sla_at_risk_notified"])
            log(ticket, None, Intervention.Action.SLA_BREACH, internal=True,
                comment="Délai de résolution dépassé.")
            _notify(ticket, f"[SLA dépassé] {ticket.reference}")
            breached += 1
        elif state == "at_risk" and not ticket.sla_at_risk_notified:
            ticket.sla_at_risk_notified = True
            ticket.save(update_fields=["sla_at_risk_notified"])
            log(ticket, None, Intervention.Action.SLA_AT_RISK, internal=True,
                comment="Plus de 75 % du délai de résolution consommé.")
            _notify(ticket, f"[SLA à risque] {ticket.reference}")
            at_risk += 1
    return at_risk, breached
