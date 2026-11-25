from django import template

register = template.Library()

SLA_LABELS = {"ok": "Dans les délais", "at_risk": "À risque",
              "breached": "Dépassé", "met": "Respecté"}


@register.filter
def sla_label(state):
    return SLA_LABELS.get(state, state)


@register.filter
def percent(value):
    try:
        return min(100, round(float(value) * 100))
    except (TypeError, ValueError):
        return 0


@register.filter
def duration_hm(td):
    """Affiche une durée sous la forme '2 j 3 h' ou '45 min'."""
    if td is None:
        return "—"
    total = int(td.total_seconds())
    sign = "-" if total < 0 else ""
    total = abs(total)
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    minutes = rem // 60
    if days:
        return f"{sign}{days} j {hours} h"
    if hours:
        return f"{sign}{hours} h {minutes:02d}"
    return f"{sign}{minutes} min"
