from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import UserProfile
from tasks.models import Task

User = get_user_model()


def make_manager(username):
    user = User.objects.create_user(username, password="pw")
    UserProfile.objects.update_or_create(
        user=user, defaults={"role": "manager", "is_approved": True}
    )
    return user


class ManagerDashboardStatsTests(TestCase):
    def setUp(self):
        self.manager = make_manager("boss")
        self.today = timezone.localdate()
        self.client.login(username="boss", password="pw")

    def make_task(self, owner=None, days_from_today=5, **extra):
        return Task.objects.create(
            title="Task", description="x", created_by=owner or self.manager,
            due_date=self.today + timedelta(days=days_from_today), **extra
        )

    def stats(self):
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        return (
            response.context["created_count"],
            response.context["finished_count"],
            response.context["overdue_count"],
        )

    def test_no_tasks_shows_zero_everywhere(self):
        self.assertEqual(self.stats(), (0, 0, 0))

    def test_counts_finished_and_overdue_tasks(self):
        self.make_task()                                      # still open
        self.make_task(completed_at=timezone.now())           # finished
        self.make_task(days_from_today=-2)                    # overdue
        self.assertEqual(self.stats(), (3, 1, 1))

    def test_a_finished_task_is_not_counted_as_overdue(self):
        self.make_task(days_from_today=-2, completed_at=timezone.now())
        self.assertEqual(self.stats(), (1, 1, 0))

    def test_other_managers_tasks_are_not_counted(self):
        other = make_manager("other")
        self.make_task(owner=other)
        self.make_task(owner=other, days_from_today=-3)
        self.assertEqual(self.stats(), (0, 0, 0))

    def test_archived_tasks_are_not_counted(self):
        self.make_task(is_archived=True, days_from_today=-3)
        self.make_task()
        self.assertEqual(self.stats(), (1, 0, 0))