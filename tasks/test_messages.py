from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import UserProfile
from .models import Task, TaskAssignment, TaskMessage

User = get_user_model()


def make_user(username, role):
    user = User.objects.create_user(username, password="pw")
    UserProfile.objects.update_or_create(
        user=user, defaults={"role": role, "is_approved": True}
    )
    return user


class TaskMessageTests(TestCase):
    def setUp(self):
        self.manager = make_user("boss", "manager")
        self.worker = make_user("worker", "employee")
        self.outsider = make_user("outsider", "employee")
        self.task = Task.objects.create(
            title="Sweep", description="x", created_by=self.manager,
            due_date=timezone.localdate(), employees_needed=2,
        )
        TaskAssignment.objects.create(task=self.task, assignee=self.worker)
        self.url = reverse("tasks:task_message_create", args=[self.task.pk])

    def test_assigned_employee_can_post(self):
        self.client.login(username="worker", password="pw")
        self.client.post(self.url, {"body": "On my way"})
        message = TaskMessage.objects.get()
        self.assertEqual(message.author, self.worker)
        self.assertEqual(message.task, self.task)

    def test_employee_who_did_not_claim_the_task_cannot_post(self):
        self.client.login(username="outsider", password="pw")
        self.client.post(self.url, {"body": "Hello"})
        self.assertEqual(TaskMessage.objects.count(), 0)

    def test_empty_message_is_rejected(self):
        self.client.login(username="worker", password="pw")
        self.client.post(self.url, {"body": "   "})
        self.assertEqual(TaskMessage.objects.count(), 0)

    def test_cannot_post_on_a_finished_task(self):
        self.task.completed_at = timezone.now()
        self.task.save()
        self.client.login(username="worker", password="pw")
        self.client.post(self.url, {"body": "Too late"})
        self.assertEqual(TaskMessage.objects.count(), 0)

    def test_anonymous_user_is_sent_to_login(self):
        response = self.client.post(self.url, {"body": "Hi"})
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response.url)