from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import UserProfile
from .models import Category, Task, TaskAssignment

User = get_user_model()


def make_user(username, role):
    user = User.objects.create_user(username, password="pw")
    UserProfile.objects.update_or_create(
        user=user, defaults={"role": role, "is_approved": True}
    )
    return user


class RepeatingTaskTests(TestCase):
    def setUp(self):
        self.manager = make_user("boss", "manager")
        self.worker = make_user("worker", "employee")
        self.due = timezone.localdate()

    def make_task(self, repeats=True, needed=1):
        return Task.objects.create(
            title="Weekly sweep", description="Sweep the floor",
            created_by=self.manager, due_date=self.due,
            employees_needed=needed, is_priority=True, repeats_weekly=repeats,
        )

    def finish(self, task, user):
        TaskAssignment.objects.get_or_create(task=task, assignee=user)
        self.client.login(username=user.username, password="pw")
        return self.client.post(reverse("tasks:mark_done", args=[task.pk]))

    def test_finishing_a_repeating_task_creates_next_week(self):
        task = self.make_task()
        self.finish(task, self.worker)
        task.refresh_from_db()
        nxt = task.next_occurrence
        self.assertIsNotNone(nxt)
        self.assertEqual(nxt.due_date, self.due + timedelta(days=7))
        self.assertEqual(nxt.title, task.title)
        self.assertTrue(nxt.repeats_weekly)
        self.assertTrue(nxt.is_priority)
        self.assertEqual(nxt.created_by, self.manager)
        self.assertEqual(nxt.assignments.count(), 0)

    def test_next_task_keeps_the_categories(self):
        task = self.make_task()
        category = Category.objects.create(name="Cleaning")
        task.categories.add(category)
        self.finish(task, self.worker)
        task.refresh_from_db()
        self.assertEqual(list(task.next_occurrence.categories.all()), [category])

    def test_a_task_that_does_not_repeat_makes_no_copy(self):
        task = self.make_task(repeats=False)
        self.finish(task, self.worker)
        self.assertEqual(Task.objects.count(), 1)

    def test_marking_done_twice_only_makes_one_copy(self):
        task = self.make_task()
        self.finish(task, self.worker)
        self.client.post(reverse("tasks:mark_done", args=[task.pk]))
        self.assertEqual(Task.objects.count(), 2)

    def test_copy_waits_until_every_employee_is_done(self):
        task = self.make_task(needed=2)
        other = make_user("other", "employee")
        TaskAssignment.objects.create(task=task, assignee=other)
        self.finish(task, self.worker)
        self.assertEqual(Task.objects.count(), 1)
        self.finish(task, other)
        self.assertEqual(Task.objects.count(), 2)