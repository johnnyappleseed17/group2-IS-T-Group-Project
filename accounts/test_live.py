from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import UserProfile

User = get_user_model()


def make_user(username, role):
    user = User.objects.create_user(username, password="pw")
    UserProfile.objects.update_or_create(
        user=user, defaults={"role": role, "is_approved": True}
    )
    return user


class LiveRegionTests(TestCase):
    def test_pages_load_the_live_script(self):
        make_user("worker", "employee")
        self.client.login(username="worker", password="pw")
        response = self.client.get(reverse("dashboard"))
        self.assertContains(response, "js/live.js")

    def test_employee_dashboard_marks_its_live_regions(self):
        make_user("worker", "employee")
        self.client.login(username="worker", password="pw")
        response = self.client.get(reverse("dashboard"))
        self.assertContains(response, 'data-live="available-tasks"')
        self.assertContains(response, 'data-live="deadlines"')

    def test_manager_dashboard_marks_its_live_regions(self):
        make_user("boss", "manager")
        self.client.login(username="boss", password="pw")
        response = self.client.get(reverse("dashboard"))
        self.assertContains(response, 'data-live="stats"')
        self.assertContains(response, 'data-live="attention"')

    def test_created_tasks_list_marks_its_live_region(self):
        make_user("boss", "manager")
        self.client.login(username="boss", password="pw")
        response = self.client.get(reverse("tasks:my_created_tasks"))
        self.assertContains(response, 'data-live="tasks"')