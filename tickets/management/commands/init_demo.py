"""Crée des données de démonstration : SLA, catégories, utilisateurs, tickets."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from tickets.models import DEFAULT_SLA_HOURS, Category, SLAPolicy, Ticket
from tickets.services import workflow

User = get_user_model()
PASSWORD = "Demo2026!"


class Command(BaseCommand):
    help = "Initialise des données de démonstration."

    @transaction.atomic
    def handle(self, *args, **options):
        for prio, (resp, res) in DEFAULT_SLA_HOURS.items():
            SLAPolicy.objects.update_or_create(
                priority=prio, defaults={"response_hours": resp, "resolution_hours": res}
            )

        def user(username, first, last, role, **extra):
            u, created = User.objects.get_or_create(
                username=username,
                defaults={"first_name": first, "last_name": last, "role": role,
                          "email": f"{username}@exemple.tg", **extra},
            )
            if created:
                u.set_password(PASSWORD)
                u.save()
            return u

        admin = user("admin", "Admin", "Système", User.Role.SUPERVISOR,
                     is_staff=True, is_superuser=True)
        sup = user("superviseur", "Afi", "Mensah", User.Role.SUPERVISOR)
        kofi = user("kofi", "Kofi", "Agbeko", User.Role.AGENT)
        ama = user("ama", "Ama", "Lawson", User.Role.AGENT)
        yao = user("yao", "Yao", "Dossou", User.Role.AGENT)
        c1 = user("client1", "Essi", "Kpodar", User.Role.CLIENT)
        c2 = user("client2", "Komi", "Adjo", User.Role.CLIENT)

        cats = {}
        for name, agents in [("Réseau et internet", [kofi]),
                             ("Logiciels", [ama, yao]),
                             ("Matériel", [yao]),
                             ("Facturation", [ama])]:
            cat, _ = Category.objects.get_or_create(name=name)
            cat.agents.set(agents)
            cats[name] = cat

        if Ticket.objects.exists():
            self.stdout.write("Des tickets existent déjà : création des exemples ignorée.")
        else:
            now = timezone.now()
            samples = [
                (c1, "Plus d'accès internet au 2e étage", "Réseau et internet", "HIGH", "HIGH", 3),
                (c2, "Facture de novembre en double", "Facturation", "LOW", "MEDIUM", 30),
                (c1, "Imprimante du secrétariat bloquée", "Matériel", "MEDIUM", "MEDIUM", 80),
                (c2, "Erreur à l'ouverture du logiciel de paie", "Logiciels", "MEDIUM", "HIGH", 20),
                (c1, "Demande d'installation de LibreOffice", "Logiciels", "LOW", "LOW", 2),
            ]
            for client, title, cat, impact, urgency, hours_ago in samples:
                t = workflow.create_ticket(
                    client=client, title=title, category=cats[cat], impact=impact,
                    urgency=urgency,
                    description=f"{title}. Merci de traiter cette demande rapidement.",
                )
                # On antidate pour rendre la démonstration des SLA parlante.
                shift = timedelta(hours=hours_ago)
                Ticket.objects.filter(pk=t.pk).update(
                    created_at=t.created_at - shift,
                    response_due=t.response_due - shift,
                    resolution_due=t.resolution_due - shift,
                )
                t.interventions.update(created_at=now - shift)

            t = Ticket.objects.get(title__startswith="Demande d'installation")
            workflow.change_status(t, Ticket.Status.IN_PROGRESS, t.agent, "Pris en charge.")
            workflow.change_status(t, Ticket.Status.RESOLVED, t.agent, "Logiciel installé.")

        self.stdout.write(self.style.SUCCESS(
            f"Données créées. Mot de passe de tous les comptes : {PASSWORD}\n"
            "Comptes : admin, superviseur, kofi, ama, yao (agents), client1, client2"
        ))
