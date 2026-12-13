from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import UserProfile
from tasks.models import Task, TaskAssignment

User = get_user_model()


def make_user(username, role):
    user = User.objects.create_user(username, password="pw")
    UserProfile.objects.update_or_create(
        user=user, defaults={"role": role, "is_approved": True}
    )
    return user


class EmployeeDashboardTests(TestCase):
    def setUp(self):
        self.manager = make_user("boss", "manager")
        self.worker = make_user("worker", "employee")
        self.today = timezone.localdate()
        self.client.login(username="worker", password="pw")

    def make_task(self, title, days=3, **extra):
        return Task.objects.create(
            title=title, description="x", created_by=self.manager,
            due_date=self.today + timedelta(days=days), **extra
        )

    def test_next_deadlines_show_only_unfinished_accepted_tasks(self):
        mine = self.make_task("Mine")
        done = self.make_task("Already done")
        TaskAssignment.objects.create(task=mine, assignee=self.worker)
        TaskAssignment.objects.create(
            task=done, assignee=self.worker, completed_at=timezone.now()
        )
        response = self.client.get(reverse("dashboard"))
        upcoming = [assignment.task for assignment in response.context["my_upcoming"]]
        self.assertEqual(upcoming, [mine])

    def test_available_task_has_an_accept_button(self):
        task = self.make_task("Open task")
        response = self.client.get(reverse("dashboard"))
        self.assertContains(response, "Open task")
        self.assertContains(
            response, f'action="{reverse("tasks:accept_task", args=[task.pk])}"'
        )

    def test_empty_dashboard_shows_friendly_messages(self):
        response = self.client.get(reverse("dashboard"))
        self.assertContains(response, "no tasks available")
        self.assertContains(response, "haven't accepted any tasks yet")