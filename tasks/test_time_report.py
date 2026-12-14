from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import UserProfile
from .models import Task, TaskAssignment

User = get_user_model()


class TimeReportTests(TestCase):
    def setUp(self):
        self.manager = User.objects.create_user("manager")
        self.manager.profile.role = UserProfile.Role.MANAGER
        self.manager.profile.save()
        self.alex = User.objects.create_user("alex")
        self.sam = User.objects.create_user("sam_employee")
        self.stock = self.make_task("Stock shelves")
        self.clean = self.make_task("Clean lobby")
        self.url = reverse("tasks:time_report")
        self.client.force_login(self.manager)

    def make_task(self, title):
        return Task.objects.create(
            title=title, description="Daily work", employees_needed=2,
            due_date=timezone.localdate(), created_by=self.manager,
        )

    def finish(self, task, employee, minutes):
        assignment = TaskAssignment.objects.create(task=task, assignee=employee)
        # Set the acceptance time after creation since Django fills it in automatically.
        assignment.completed_at = timezone.now()
        assignment.claimed_at = assignment.completed_at - timedelta(minutes=minutes)
        assignment.save()

    def test_manager_can_open_an_empty_report_from_the_dashboard(self):
        dashboard = self.client.get(reverse("dashboard"))
        self.assertContains(dashboard, self.url)
        self.assertContains(dashboard, "Time Reports")
        response = self.client.get(self.url)
        self.assertContains(response, "Time Reports")
        self.assertEqual(response.context["page_obj"].paginator.count, 0)

    def test_only_approved_managers_can_view_reports(self):
        self.client.logout()
        self.assertRedirects(self.client.get(self.url), reverse("login") + "?next=" + self.url)
        self.client.force_login(self.alex)
        self.assertNotContains(self.client.get(reverse("dashboard")), self.url)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.manager.profile.is_approved = False
        self.manager.profile.save()
        self.client.force_login(self.manager)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_report_does_not_accept_posts(self):
        self.assertEqual(self.client.post(self.url).status_code, 405)

    def test_each_employee_has_their_own_average_and_completed_count(self):
        self.finish(self.stock, self.alex, 90)
        self.finish(self.clean, self.alex, 40)
        self.finish(self.stock, self.sam, 25 * 60 + 15)
        TaskAssignment.objects.create(task=self.make_task("Delivery"), assignee=self.alex)

        response = self.client.get(self.url)
        self.assertContains(response, "1h 30m")
        self.assertContains(response, "25h 15m")
        self.assertContains(response, "In progress")
        # Alex's unfinished delivery should not change the average of 90 and 40 minutes.
        rows = {row["assignee__username"]: row for row in response.context["summary"]}
        self.assertEqual(rows["alex"]["completed"], 2)
        self.assertEqual(rows["alex"]["average"], "1h 5m")
        self.assertEqual(rows[self.sam.username]["completed"], 1)
        self.assertEqual(rows[self.sam.username]["average"], "25h 15m")

    def test_task_closure_does_not_count_as_an_employee_finishing(self):
        self.finish(self.stock, self.alex, 15)
        TaskAssignment.objects.create(task=self.clean, assignee=self.alex)
        self.clean.completed_at = timezone.now()
        self.clean.save()
        response = self.client.get(self.url)
        self.assertContains(response, "Task closed")
        self.assertEqual(response.context["summary"][0]["completed"], 1)
        self.assertEqual(response.context["summary"][0]["average"], "15m")

    def test_filters_work_separately_and_together(self):
        self.finish(self.stock, self.alex, 5)
        self.finish(self.stock, self.sam, 20)
        self.finish(self.clean, self.alex, 30)

        by_employee = self.client.get(self.url, {"employee": self.alex.pk})
        self.assertEqual(by_employee.context["page_obj"].paginator.count, 2)
        self.assertEqual(len(by_employee.context["summary"]), 1)
        self.assertEqual(by_employee.context["summary"][0]["completed"], 2)
        by_task = self.client.get(self.url, {"task": self.stock.pk})
        self.assertEqual(by_task.context["page_obj"].paginator.count, 2)
        self.assertEqual(len(by_task.context["summary"]), 2)
        both = self.client.get(self.url, {"employee": self.alex.pk, "task": self.stock.pk})
        self.assertEqual(both.context["page_obj"].paginator.count, 1)
        self.assertEqual(both.context["summary"][0]["average"], "5m")
        no_match = self.client.get(self.url, {"employee": self.sam.pk, "task": self.clean.pk})
        self.assertEqual(no_match.context["page_obj"].paginator.count, 0)

    def test_private_tasks_and_employees_do_not_appear_even_in_filter_choices(self):
        self.finish(self.stock, self.alex, 12)
        other = User.objects.create_user("other_manager")
        other.profile.role = UserProfile.Role.MANAGER
        other.profile.save()
        self.clean.created_by = other
        self.clean.save()
        self.finish(self.clean, self.sam, 42)
        self.finish(self.clean, self.alex, 55)

        for filters in ({}, {"task": self.clean.pk}, {"employee": self.sam.pk}):
            with self.subTest(filters=filters):
                response = self.client.get(self.url, filters)
                self.assertNotContains(response, self.clean.title)
                self.assertNotContains(response, self.sam.username)
                expected = 0 if filters else 1
                self.assertEqual(response.context["page_obj"].paginator.count, expected)
                self.assertEqual(len(response.context["summary"]), expected)

    def test_invalid_filter_does_not_show_an_unfiltered_report(self):
        self.finish(self.stock, self.alex, 5)
        response = self.client.get(self.url, {"task": "bad-id"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["page_obj"].paginator.count, 0)
        self.assertFalse(response.context["summary"])

    def test_summary_includes_all_filtered_pages(self):
        for i in range(10):
            self.finish(self.make_task(f"Job {i}"), self.alex, 10)
        self.finish(self.stock, self.alex, 65)
        self.finish(self.stock, self.sam, 90)
        response = self.client.get(self.url, {"employee": self.alex.pk, "page": 2})
        self.assertEqual(len(response.context["page_obj"]), 1)
        self.assertEqual(len(response.context["summary"]), 1)
        self.assertEqual(response.context["summary"][0]["completed"], 11)
        self.assertEqual(response.context["summary"][0]["average"], "15m")
