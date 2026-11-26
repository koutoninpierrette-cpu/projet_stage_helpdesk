from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Avg, Count, F, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import (AssignForm, CommentForm, PriorityForm, StatusForm,
                    TicketCreateForm, TicketFilterForm)
from .models import Priority, Ticket
from .services import workflow


def visible_tickets(user):
    """Tickets visibles selon le rôle."""
    qs = Ticket.objects.select_related("client", "agent", "category")
    if user.is_supervisor:
        return qs
    if user.is_agent:
        # Tickets attribués à l'agent, ainsi que ceux qu'il a lui-même ouverts.
        return qs.filter(Q(agent=user) | Q(client=user))
    return qs.filter(client=user)


def get_ticket_for(user, pk):
    ticket = visible_tickets(user).filter(pk=pk).first()
    if ticket is None:
        raise Http404("Ticket introuvable.")
    return ticket


@login_required
def dashboard(request):
    tickets = visible_tickets(request.user)
    open_tickets = [t for t in tickets.filter(status__in=Ticket.OPEN_STATUSES)]
    resolved = tickets.filter(resolved_at__isnull=False)
    resolved_count = resolved.count()
    met = resolved.filter(resolved_at__lte=F("resolution_due")).count()
    avg = resolved.aggregate(d=Avg(F("resolved_at") - F("created_at") - F("total_paused")))["d"]

    by_status = dict(tickets.values_list("status").annotate(n=Count("id")))
    by_priority = dict(
        tickets.filter(status__in=Ticket.OPEN_STATUSES)
        .values_list("priority").annotate(n=Count("id"))
    )
    watchlist = sorted(
        (t for t in open_tickets if t.sla_state in ("at_risk", "breached")),
        key=lambda t: t.resolution_due,
    )
    context = {
        "open_count": len(open_tickets),
        "unassigned": sum(1 for t in open_tickets if t.agent_id is None),
        "breached_count": sum(1 for t in open_tickets if t.sla_state == "breached"),
        "sla_rate": round(100 * met / resolved_count) if resolved_count else None,
        "avg_resolution": avg,
        "status_rows": [(s, by_status.get(s.value, 0)) for s in Ticket.Status],
        "priority_rows": [(p, by_priority.get(p.value, 0)) for p in Priority],
        "watchlist": watchlist[:8],
        "recent": tickets[:6],
    }
    return render(request, "tickets/dashboard.html", context)


@login_required
def ticket_list(request):
    form = TicketFilterForm(request.GET or None)
    tickets = visible_tickets(request.user)
    sla_filter = ""
    if form.is_valid():
        d = form.cleaned_data
        if d["q"]:
            tickets = tickets.filter(
                Q(reference__icontains=d["q"]) | Q(title__icontains=d["q"])
                | Q(description__icontains=d["q"])
            )
        if d["status"]:
            tickets = tickets.filter(status=d["status"])
        if d["priority"]:
            tickets = tickets.filter(priority=d["priority"])
        sla_filter = d["sla"]
    tickets = list(tickets)
    if sla_filter:
        tickets = [t for t in tickets if t.is_open and t.sla_state == sla_filter]
    return render(request, "tickets/ticket_list.html", {"tickets": tickets, "form": form})


@login_required
def ticket_create(request):
    if request.method == "POST":
        form = TicketCreateForm(request.POST)
        if form.is_valid():
            ticket = workflow.create_ticket(client=request.user, **form.cleaned_data)
            messages.success(request, f"Ticket {ticket.reference} créé.")
            return redirect("tickets:detail", pk=ticket.pk)
    else:
        form = TicketCreateForm()
    return render(request, "tickets/ticket_form.html", {"form": form})


@login_required
def ticket_detail(request, pk):
    ticket = get_ticket_for(request.user, pk)
    history = ticket.interventions.select_related("author")
    if not request.user.is_staff_member:
        history = history.filter(is_internal=False)
    transitions = workflow.allowed_transitions(ticket, request.user)
    can_handle = workflow.can_handle(ticket, request.user)
    context = {
        "ticket": ticket,
        "history": history,
        "can_handle": can_handle,
        "comment_form": CommentForm(),
        "status_form": StatusForm(choices=transitions) if transitions else None,
        "assign_form": AssignForm(initial={"agent": ticket.agent})
        if request.user.is_supervisor and ticket.is_open else None,
        "priority_form": PriorityForm(initial={"priority": ticket.priority})
        if can_handle and ticket.is_open else None,
    }
    return render(request, "tickets/ticket_detail.html", context)


def _run(request, ticket, action, success_message):
    try:
        action()
        messages.success(request, success_message)
    except (PermissionDenied, ValidationError) as exc:
        messages.error(request, " ".join(getattr(exc, "messages", [str(exc)])) or "Action refusée.")
    return redirect("tickets:detail", pk=ticket.pk)


@login_required
@require_POST
def ticket_comment(request, pk):
    ticket = get_ticket_for(request.user, pk)
    form = CommentForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Le message est vide.")
        return redirect("tickets:detail", pk=pk)
    d = form.cleaned_data
    return _run(request, ticket,
                lambda: workflow.add_comment(ticket, request.user, d["text"], d["internal"]),
                "Message ajouté.")


@login_required
@require_POST
def ticket_status(request, pk):
    ticket = get_ticket_for(request.user, pk)
    form = StatusForm(request.POST, choices=workflow.allowed_transitions(ticket, request.user))
    if not form.is_valid():
        messages.error(request, "Ce changement de statut n'est pas autorisé.")
        return redirect("tickets:detail", pk=pk)
    d = form.cleaned_data
    return _run(request, ticket,
                lambda: workflow.change_status(ticket, d["status"], request.user, d["comment"]),
                "Statut mis à jour.")


@login_required
@require_POST
def ticket_assign(request, pk):
    ticket = get_ticket_for(request.user, pk)
    form = AssignForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Choisissez un agent.")
        return redirect("tickets:detail", pk=pk)
    agent = form.cleaned_data["agent"]
    return _run(request, ticket, lambda: workflow.assign(ticket, agent, request.user),
                f"Ticket attribué à {agent}.")


@login_required
@require_POST
def ticket_priority(request, pk):
    ticket = get_ticket_for(request.user, pk)
    form = PriorityForm(request.POST)
    if not form.is_valid():
        return redirect("tickets:detail", pk=pk)
    d = form.cleaned_data
    return _run(request, ticket,
                lambda: workflow.change_priority(ticket, d["priority"], request.user, d["comment"]),
                "Priorité modifiée, échéances recalculées.")
