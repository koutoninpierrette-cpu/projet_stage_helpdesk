from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from tickets.models import Category, Intervention, Priority, Ticket, compute_priority
from tickets.services import workflow
from tickets.services.sla import check_sla

User = get_user_model()
S = Ticket.Status


class BaseCase(TestCase):
    def setUp(self):
        self.client_user = User.objects.create_user("cli", password="x", role=User.Role.CLIENT)
        self.agent1 = User.objects.create_user("a1", password="x", role=User.Role.AGENT)
        self.agent2 = User.objects.create_user("a2", password="x", role=User.Role.AGENT)
        self.sup = User.objects.create_user("sup", password="x", role=User.Role.SUPERVISOR)
        self.cat = Category.objects.create(name="Réseau")
        self.cat.agents.add(self.agent2)

    def new_ticket(self, impact="MEDIUM", urgency="MEDIUM", **kw):
        return workflow.create_ticket(client=self.client_user, title="Test", description="d",
                                      category=self.cat, impact=impact, urgency=urgency, **kw)


class PriorityTests(BaseCase):
    def test_matrix(self):
        self.assertEqual(compute_priority("HIGH", "HIGH"), Priority.CRITICAL)
        self.assertEqual(compute_priority("LOW", "LOW"), Priority.LOW)

    def test_due_dates_follow_priority(self):
        t = self.new_ticket("HIGH", "HIGH")
        self.assertEqual(t.resolution_due - t.created_at, timedelta(hours=4))
        self.assertTrue(t.reference.startswith("TCK-"))


class AssignmentTests(BaseCase):
    def test_auto_assign_to_category_specialist(self):
        t = self.new_ticket()
        self.assertEqual(t.agent, self.agent2)
        self.assertEqual(t.status, S.ASSIGNED)

    def test_least_loaded_agent(self):
        self.cat.agents.clear()
        first = self.new_ticket()
        second = self.new_ticket()
        self.assertNotEqual(first.agent, second.agent)

    def test_only_supervisor_can_assign(self):
        t = self.new_ticket()
        with self.assertRaises(PermissionDenied):
            workflow.assign(t, self.agent1, by=self.agent2)
        workflow.assign(t, self.agent1, by=self.sup)
        self.assertEqual(t.agent, self.agent1)


class StatusAndSLATests(BaseCase):
    def test_invalid_transition_refused(self):
        t = self.new_ticket()
        with self.assertRaises(PermissionDenied):
            workflow.change_status(t, S.CLOSED, self.agent2)

    def test_pause_extends_deadline(self):
        t = self.new_ticket()
        due_before = t.resolution_due
        workflow.change_status(t, S.WAITING, self.agent2)
        later = timezone.now() + timedelta(hours=2)
        with mock.patch("django.utils.timezone.now", return_value=later):
            workflow.change_status(t, S.IN_PROGRESS, self.agent2)
        self.assertAlmostEqual((t.resolution_due - due_before).total_seconds(), 7200, delta=5)

    def test_resolve_and_client_closes(self):
        t = self.new_ticket()
        workflow.change_status(t, S.IN_PROGRESS, self.agent2)
        workflow.change_status(t, S.RESOLVED, self.agent2)
        self.assertEqual(t.sla_state, "met")
        workflow.change_status(t, S.CLOSED, self.client_user)
        self.assertIsNotNone(t.closed_at)

    def test_priority_change_recomputes_sla(self):
        t = self.new_ticket("LOW", "LOW")
        workflow.change_priority(t, Priority.CRITICAL, self.agent2)
        self.assertEqual(t.resolution_due - t.created_at, timedelta(hours=4))

    def test_breach_detected_once(self):
        t = self.new_ticket("HIGH", "HIGH")
        later = timezone.now() + timedelta(hours=5)
        with mock.patch("django.utils.timezone.now", return_value=later):
            self.assertEqual(check_sla(), (0, 1))
            self.assertEqual(check_sla(), (0, 0))
        self.assertTrue(t.interventions.filter(action=Intervention.Action.SLA_BREACH).exists())


class HistoryTests(BaseCase):
    def test_history_is_immutable(self):
        t = self.new_ticket()
        entry = t.interventions.first()
        entry.comment = "modifié"
        with self.assertRaises(ValidationError):
            entry.save()
        with self.assertRaises(ValidationError):
            entry.delete()

    def test_every_action_is_logged(self):
        t = self.new_ticket()
        workflow.add_comment(t, self.agent2, "Bonjour")
        actions = list(t.interventions.values_list("action", flat=True))
        self.assertEqual(actions, ["CREATED", "ASSIGNED", "COMMENT"])
        t.refresh_from_db()
        self.assertIsNotNone(t.first_response_at)


class ViewTests(BaseCase):
    def test_client_cannot_see_other_ticket(self):
        t = self.new_ticket()
        other = User.objects.create_user("other", password="x", role=User.Role.CLIENT)
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse("tickets:detail", args=[t.pk])).status_code, 404)

    def test_pages_render(self):
        t = self.new_ticket()
        workflow.add_comment(t, self.agent2, "Note", internal=True)
        for user in (self.client_user, self.agent2, self.sup):
            self.client.force_login(user)
            for url in (reverse("tickets:dashboard"), reverse("tickets:list"),
                        reverse("tickets:create"), reverse("tickets:detail", args=[t.pk])):
                self.assertEqual(self.client.get(url).status_code, 200, (user, url))
        self.client.force_login(self.client_user)
        self.assertNotContains(self.client.get(reverse("tickets:detail", args=[t.pk])), "Note")
