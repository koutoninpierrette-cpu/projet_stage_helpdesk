"""Scénarios de bout en bout via HTTP (client de test Django)."""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from tickets.models import Category, Intervention, Ticket
from tickets.services import workflow

User = get_user_model()
S = Ticket.Status


class EndToEndTests(TestCase):
    def setUp(self):
        self.agent = User.objects.create_user("agent", password="x", role=User.Role.AGENT,
                                              first_name="Kofi")
        self.agent2 = User.objects.create_user("agent2", password="x", role=User.Role.AGENT)
        self.sup = User.objects.create_user("sup", password="x", role=User.Role.SUPERVISOR)
        self.cat = Category.objects.create(name="Réseau")
        self.cat.agents.add(self.agent)

    def test_full_lifecycle(self):
        # 1. Inscription d'un client
        r = self.client.post(reverse("signup"), {
            "username": "essi", "first_name": "Essi", "last_name": "K",
            "email": "essi@exemple.tg", "phone": "",
            "password1": "MotDePasse!2026", "password2": "MotDePasse!2026",
        })
        self.assertRedirects(r, reverse("tickets:dashboard"))
        client_user = User.objects.get(username="essi")
        self.assertTrue(client_user.is_client)

        # 2. Création d'un ticket
        r = self.client.post(reverse("tickets:create"), {
            "title": "Plus d'internet", "category": self.cat.pk,
            "description": "Aucune connexion", "impact": "HIGH", "urgency": "HIGH",
        })
        ticket = Ticket.objects.get()
        self.assertRedirects(r, reverse("tickets:detail", args=[ticket.pk]))
        self.assertEqual(ticket.agent, self.agent)
        self.assertEqual(ticket.status, S.ASSIGNED)
        self.assertEqual(ticket.priority, "CRITICAL")
        self.client.post(reverse("logout"))

        # 3. Le superviseur réattribue
        self.client.force_login(self.sup)
        self.client.post(reverse("tickets:assign", args=[ticket.pk]), {"agent": self.agent2.pk})
        ticket.refresh_from_db()
        self.assertEqual(ticket.agent, self.agent2)

        # 4. L'agent traite : en cours, priorité, note interne, attente client
        self.client.force_login(self.agent2)
        url = lambda name: reverse(f"tickets:{name}", args=[ticket.pk])
        self.client.post(url("status"), {"status": S.IN_PROGRESS, "comment": "Je regarde"})
        self.client.post(url("priority"), {"priority": "HIGH", "comment": "Un seul site"})
        self.client.post(url("comment"), {"text": "Secret", "internal": "on"})
        self.client.post(url("status"), {"status": S.WAITING, "comment": "Redémarrez la box"})
        ticket.refresh_from_db()
        self.assertEqual(ticket.priority, "HIGH")
        self.assertEqual(ticket.status, S.WAITING)
        self.assertTrue(ticket.is_paused)

        # 5. La réponse du client relance le traitement
        self.client.force_login(client_user)
        self.client.post(url("comment"), {"text": "C'est fait, toujours en panne"})
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, S.IN_PROGRESS)
        self.assertFalse(ticket.is_paused)
        self.assertNotContains(self.client.get(url("detail")), "Secret")

        # 6. Résolution puis clôture par le client
        self.client.force_login(self.agent2)
        self.client.post(url("status"), {"status": S.RESOLVED, "comment": "Box remplacée"})
        self.client.force_login(client_user)
        self.client.post(url("status"), {"status": S.CLOSED})
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, S.CLOSED)

        # 7. Plus de message sur un ticket fermé
        n = ticket.interventions.count()
        self.client.post(url("comment"), {"text": "Encore un mot"})
        self.assertEqual(ticket.interventions.count(), n)

        # 8. Toutes les pages s'affichent, avec un ticket résolu dans les statistiques
        for user in (client_user, self.agent2, self.sup):
            self.client.force_login(user)
            for page in (reverse("tickets:dashboard"), reverse("tickets:list"),
                         reverse("tickets:list") + "?sla=breached&status=CLOSED&q=internet",
                         url("detail")):
                self.assertEqual(self.client.get(page).status_code, 200, (user, page))

    def test_agent_can_open_and_see_own_ticket(self):
        self.client.force_login(self.agent2)
        r = self.client.post(reverse("tickets:create"), {
            "title": "Mon PC", "category": self.cat.pk, "description": "lent",
            "impact": "LOW", "urgency": "LOW",
        })
        ticket = Ticket.objects.get()
        self.assertNotEqual(ticket.agent, self.agent2)
        self.assertEqual(self.client.get(r.url).status_code, 200)

    def test_createsuperuser_acts_as_supervisor(self):
        root = User.objects.create_superuser("root", "root@exemple.tg", "x")
        self.assertFalse(root.is_client)
        self.assertEqual(root.role, User.Role.SUPERVISOR)
        t = workflow.create_ticket(client=self.agent, title="t", description="d",
                                   category=self.cat, impact="LOW", urgency="LOW")
        self.client.force_login(root)
        self.client.post(reverse("tickets:comment", args=[t.pk]), {"text": "Vu"})
        self.assertTrue(t.interventions.filter(action=Intervention.Action.COMMENT).exists())

    def test_login_logout_and_admin(self):
        r = self.client.post(reverse("login"), {"username": "sup", "password": "x"})
        self.assertRedirects(r, reverse("tickets:dashboard"))
        r = self.client.post(reverse("logout"))
        self.assertRedirects(r, reverse("login"), fetch_redirect_response=False)
        self.assertEqual(self.client.get(reverse("tickets:dashboard")).status_code, 302)
        root = User.objects.create_superuser("root", "root@exemple.tg", "x")
        self.client.force_login(root)
        for name in ("admin:index", "admin:tickets_ticket_changelist",
                     "admin:tickets_intervention_changelist", "admin:accounts_user_changelist"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        t = workflow.create_ticket(client=self.agent, title="t", description="d",
                                   category=self.cat, impact="LOW", urgency="LOW")
        r = self.client.get(reverse("admin:tickets_ticket_change", args=[t.pk]))
        self.assertEqual(r.status_code, 200)
