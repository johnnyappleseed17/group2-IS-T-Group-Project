from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse


class RegisterTests(TestCase):
    def data(self, **changes):
        base = {
            "username": "newbie",
            "first_name": "New",
            "last_name": "Person",
            "email": "newbie@example.com",
            "password1": "Sturdy-pass-4821",
            "password2": "Sturdy-pass-4821",
        }
        base.update(changes)
        return base

    def test_valid_sign_up_creates_the_user_and_goes_to_login(self):
        response = self.client.post(reverse("register"), self.data())
        self.assertRedirects(response, reverse("login"))
        self.assertTrue(User.objects.filter(username="newbie").exists())

    def test_mismatched_passwords_show_an_error_and_create_nothing(self):
        response = self.client.post(
            reverse("register"), self.data(password2="Something-else-1234")
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "password fields")
        self.assertFalse(User.objects.filter(username="newbie").exists())