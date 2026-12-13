from django.test import TestCase


class ErrorPageTests(TestCase):
    def test_missing_page_shows_the_friendly_404_page(self):
        response = self.client.get("/this-page-does-not-exist/")
        self.assertContains(response, "Page not found", status_code=404)
        self.assertContains(response, "Go to the home page", status_code=404)