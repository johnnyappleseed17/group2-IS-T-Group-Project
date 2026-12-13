from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import UserProfile
from .models import Task

User = get_user_model()


class SortTests(TestCase):
    def setUp(self):
        self.manager = User.objects.create_user("boss", password="pw")
        UserProfile.objects.update_or_create(
            user=self.manager, defaults={"role": "manager", "is_approved": True}
        )
        today = timezone.localdate()
        self.sooner = Task.objects.create(
            title="Sooner", description="x", created_by=self.manager,
            due_date=today + timedelta(days=1),
        )
        self.later = Task.objects.create(
            title="Later but priority", description="x", created_by=self.manager,
            due_date=today + timedelta(days=9), is_priority=True,
        )
        self.client.login(username="boss", password="pw")
        self.url = reverse("tasks:my_created_tasks")

    def order(self, **params):
        response = self.client.get(self.url, params)
        return list(response.context["tasks"])

    def test_default_order_puts_priority_first(self):
        self.assertEqual(self.order(), [self.later, self.sooner])

    def test_due_date_soonest_first_ignores_priority(self):
        self.assertEqual(self.order(sort="due_asc"), [self.sooner, self.later])

    def test_due_date_latest_first(self):
        self.assertEqual(self.order(sort="due_desc"), [self.later, self.sooner])

    def test_unknown_sort_value_falls_back_to_default(self):
        self.assertEqual(self.order(sort="nonsense"), [self.later, self.sooner])