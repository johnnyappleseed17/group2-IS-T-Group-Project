"""Browser tests: a real Chrome window opens and plays each test out on screen.

They are skipped unless SHOW_BROWSER is set, so the normal test run, other
computers and PythonAnywhere are not affected. To run them (PowerShell):

    $env:SHOW_BROWSER="1"; python manage.py test tasks.test_browser -v 2

Needs:  pip install selenium   and Google Chrome installed.
"""
import os
import time
import unittest
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import UserProfile
from .models import Task, TaskAssignment, TaskMessage

try:
    from selenium import webdriver
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.webdriver.support.ui import WebDriverWait

    HAVE_SELENIUM = True
except ImportError:  # selenium is only needed for these tests
    HAVE_SELENIUM = False

User = get_user_model()
PASSWORD = "pw12345!"
PAUSE = float(os.environ.get("BROWSER_PAUSE", "1"))  # seconds between steps


def make_user(username, role):
    user = User.objects.create_user(username, password=PASSWORD)
    UserProfile.objects.update_or_create(
        user=user, defaults={"role": role, "is_approved": True}
    )
    return user


@unittest.skipUnless(
    HAVE_SELENIUM and os.environ.get("SHOW_BROWSER"),
    "Set SHOW_BROWSER=1 (and install selenium) to run the browser tests.",
)
class BrowserTests(StaticLiveServerTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        options = webdriver.ChromeOptions()
        options.add_argument("--start-maximized")
        options.add_experimental_option(
            "prefs",
            {"credentials_enable_service": False, "profile.password_manager_enabled": False},
        )
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        cls.browser = webdriver.Chrome(options=options)
        cls.wait = WebDriverWait(cls.browser, 10)

    @classmethod
    def tearDownClass(cls):
        cls.browser.quit()
        super().tearDownClass()

    def setUp(self):
        self.manager = make_user("boss", "manager")
        self.worker = make_user("worker", "employee")

    # ---- helpers -------------------------------------------------------
    def pause(self, seconds=None):
        time.sleep(PAUSE if seconds is None else seconds)

    def open(self, url_name, *args):
        self.browser.get(self.live_server_url + reverse(url_name, args=args))
        self.pause(0.5)

    def type_into(self, element_id, text):
        field = self.browser.find_element(By.ID, element_id)
        field.clear()
        for letter in text:
            field.send_keys(letter)
            time.sleep(0.03)

    def log_in(self, username):
        self.open("login")
        self.type_into("id_username", username)
        self.type_into("id_password", PASSWORD)
        self.pause(0.5)
        self.browser.find_element(
            By.CSS_SELECTOR, "form[action$='/accounts/login/'] button[type='submit']"
        ).click()
        self.wait.until(EC.url_contains("/dashboard/"))
        self.pause()

    def see(self, text):
        self.wait.until(
            EC.text_to_be_present_in_element((By.TAG_NAME, "body"), text)
        )
        self.pause()

    def make_task(self, title="Restock the shelves", needed=2):
        return Task.objects.create(
            title=title,
            description="Fill every shelf in aisle 3.",
            created_by=self.manager,
            due_date=timezone.localdate() + timedelta(days=5),
            employees_needed=needed,
        )

    # ---- the three tests ----------------------------------------------
    def test_manager_creates_a_task(self):
        self.log_in("boss")
        self.open("tasks:my_created_tasks")
        self.browser.find_element(By.LINK_TEXT, "Create task").click()
        self.wait.until(EC.presence_of_element_located((By.ID, "id_title")))

        self.type_into("id_title", "Clean the break room")
        self.type_into("id_description", "Wipe the counters and empty the bins.")
        due = (timezone.localdate() + timedelta(days=7)).isoformat()
        self.browser.execute_script(
            "document.getElementById('id_due_date').value = arguments[0];", due
        )
        self.type_into("id_employees_needed", "2")
        self.pause()
        submit = self.browser.find_element(
            By.CSS_SELECTOR, "form.task-form button[type='submit']"
        )
        self.browser.execute_script(
            "arguments[0].scrollIntoView({block: 'center'});", submit
        )
        self.pause(0.5)
        submit.click()

        self.see("Task created.")
        self.see("Clean the break room")
        self.assertTrue(
            Task.objects.filter(title="Clean the break room", created_by=self.manager).exists()
        )

    def test_employee_accepts_a_task(self):
        task = self.make_task()
        self.log_in("worker")
        self.see("Restock the shelves")

        self.browser.find_element(
            By.XPATH,
            "//article[.//a[normalize-space()='Restock the shelves']]"
            "//button[normalize-space()='Accept task']",
        ).click()

        self.wait.until(EC.url_contains("/tasks/accepted/"))
        self.see("You accepted the task.")
        self.see("Restock the shelves")
        self.assertTrue(
            TaskAssignment.objects.filter(task=task, assignee=self.worker).exists()
        )

    def test_assigned_employee_posts_a_message(self):
        task = self.make_task()
        TaskAssignment.objects.create(task=task, assignee=self.worker)
        self.log_in("worker")
        self.open("tasks:task_detail", task.pk)
        self.see("Team messages")

        self.type_into("id_body", "I will start on aisle 3 after lunch.")
        self.pause()
        self.browser.find_element(
            By.XPATH, "//button[normalize-space()='Post message']"
        ).click()

        self.see("Message posted.")
        self.see("I will start on aisle 3 after lunch.")
        message = TaskMessage.objects.get()
        self.assertEqual(message.author, self.worker)
        self.assertEqual(message.task, task)