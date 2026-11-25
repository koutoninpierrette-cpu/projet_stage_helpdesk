from django import forms
from django.contrib.auth import get_user_model

from .models import Category, Level, Priority, Ticket

User = get_user_model()


class TicketCreateForm(forms.Form):
    title = forms.CharField(label="Objet de la demande", max_length=200)
    category = forms.ModelChoiceField(label="Catégorie", queryset=Category.objects.all())
    description = forms.CharField(
        label="Description", widget=forms.Textarea(attrs={"rows": 6}),
        help_text="Décrivez le problème, les messages d'erreur et ce que vous avez déjà essayé.",
    )
    impact = forms.ChoiceField(
        label="Qui est touché ?", choices=Level.choices, initial=Level.MEDIUM,
        help_text="Élevé : toute l'entreprise · Moyen : un service · Faible : une personne",
    )
    urgency = forms.ChoiceField(
        label="Êtes-vous bloqué ?", choices=Level.choices, initial=Level.MEDIUM,
        help_text="Élevé : travail impossible · Moyen : gênant · Faible : peut attendre",
    )


class CommentForm(forms.Form):
    text = forms.CharField(label="Message", widget=forms.Textarea(attrs={"rows": 3}))
    internal = forms.BooleanField(label="Note interne (invisible pour le client)", required=False)


class StatusForm(forms.Form):
    status = forms.ChoiceField(label="Nouveau statut")
    comment = forms.CharField(label="Commentaire", required=False,
                              widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args, choices=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["status"].choices = [(c, Ticket.Status(c).label) for c in choices]


class AssignForm(forms.Form):
    agent = forms.ModelChoiceField(
        label="Agent", queryset=User.objects.filter(role=User.Role.AGENT, is_active=True)
    )


class PriorityForm(forms.Form):
    priority = forms.ChoiceField(label="Priorité", choices=Priority.choices)
    comment = forms.CharField(label="Justification", required=False)


class TicketFilterForm(forms.Form):
    q = forms.CharField(label="Recherche", required=False, widget=forms.TextInput(
        attrs={"placeholder": "Référence, objet, description…", "type": "search"}))
    status = forms.ChoiceField(
        label="Statut", required=False, choices=[("", "Tous")] + list(Ticket.Status.choices)
    )
    priority = forms.ChoiceField(
        label="Priorité", required=False, choices=[("", "Toutes")] + list(Priority.choices)
    )
    sla = forms.ChoiceField(
        label="SLA", required=False,
        choices=[("", "Tous"), ("at_risk", "À risque"), ("breached", "Dépassé")],
    )
