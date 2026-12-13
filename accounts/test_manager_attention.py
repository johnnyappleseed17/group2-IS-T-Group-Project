from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import ManagerApplication, UserProfile
from tasks.models import Task, TaskAssignment

User = get_user_model()


def make_user(username, role):
    user = User.objects.create_user(username, password="pw")
    UserProfile.objects.update_or_create(
        user=user, defaults={"role": role, "is_approved": True}
    )
    return user


class ManagerAttentionTests(TestCase):
    def setUp(self):
        self.manager = make_user("boss", "manager")
        self.worker = make_user("worker", "employee")
        self.today = timezone.localdate()
        self.client.login(username="boss", password="pw")

    def make_task(self, title, days):
        return Task.objects.create(
            title=title, description="x", created_by=self.manager,
            due_date=self.today + timedelta(days=days),
        )

    def dashboard(self):
        return self.client.get(reverse("dashboard"))

    def test_overdue_task_is_listed_as_needing_attention(self):
        late = self.make_task("Late task", -2)
        self.make_task("Fine task", 5)
        self.assertEqual(self.dashboard().context["needs_attention"], [late])

    def test_only_unclaimed_tasks_are_listed_as_waiting(self):
        waiting = self.make_task("Nobody yet", 5)
        taken = self.make_task("Taken", 5)
        TaskAssignment.objects.create(task=taken, assignee=self.worker)
        self.assertEqual(self.dashboard().context["unclaimed_tasks"], [waiting])

    def test_pending_application_count_is_shown(self):
        ManagerApplication.objects.create(user=self.worker, reason="Ready")
        response = self.dashboard()
        self.assertEqual(response.context["pending_applications"], 1)
        self.assertContains(response, "Manager approvals")