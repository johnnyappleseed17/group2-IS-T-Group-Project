from datetime import timedelta

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

# A task counts as "due soon" (yellow) when it is due within this many days.
DUE_SOON_DAYS = 3


class Category(models.Model):
    name = models.CharField(max_length=50, unique=True)
    color = models.CharField(max_length=7, blank=True, help_text="Optional hex color, like #2E7D32")

    class Meta:
        verbose_name_plural = "categories"
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def text_color(self):
        """Dark or white text, whichever is easier to read on this category's color."""
        color = (self.color or "").lstrip("#")
        if len(color) != 6:
            return ""
        try:
            red, green, blue = (int(color[i:i + 2], 16) for i in (0, 2, 4))
        except ValueError:
            return ""
        return "#212529" if (red * 299 + green * 587 + blue * 114) / 1000 > 150 else "#ffffff"


class Task(models.Model):
    title = models.CharField(max_length=200)
    description = models.TextField()
    due_date = models.DateField()
    employees_needed = models.PositiveSmallIntegerField(
        default=1, validators=[MinValueValidator(1)]
    )
    is_priority = models.BooleanField(
        default=False,
        help_text="Priority tasks are shown first and marked with a badge.",
    )
    categories = models.ManyToManyField(Category, blank=True, related_name="tasks")

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="tasks_posted",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    is_archived = models.BooleanField(default=False)
    archived_at = models.DateTimeField(null=True, blank=True)

    completed_at = models.DateTimeField(null=True, blank=True)
    completed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="tasks_completed",
    )

    repeats_weekly = models.BooleanField(default=False)
    next_occurrence = models.OneToOneField(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="previous_occurrence",
    )

    class Meta:
        ordering = ["due_date"]

    def __str__(self):
        return self.title

    # ---- Helpers: worked out when needed, not stored in the database ----

    @property
    def claimed_count(self):
        """How many people have claimed this task."""
        return self.assignments.count()

    @property
    def spots_left(self):
        """How many more people the task still needs (never below 0)."""
        return max(self.employees_needed - self.claimed_count, 0)

    @property
    def is_full(self):
        return self.spots_left == 0

    @property
    def is_finished(self):
        """Finished if someone marked the whole task complete, or if everyone
        who claimed it has marked their part done."""
        if self.completed_at is not None:
            return True
        claims = self.assignments.all()
        return claims.exists() and not claims.filter(completed_at__isnull=True).exists()

    @property
    def status(self):
        """'finished', 'claimed' (at least one person), or 'unclaimed'."""
        if self.is_finished:
            return "finished"
        if self.claimed_count > 0:
            return "claimed"
        return "unclaimed"

    @property
    def is_overdue(self):
        return not self.is_finished and self.due_date < timezone.localdate()

    @property
    def due_color(self):
        """'red' = overdue, 'yellow' = due soon, 'green' = plenty of time,
        'done' = finished (no deadline color needed)."""
        if self.is_finished:
            return "done"
        today = timezone.localdate()
        if self.due_date < today:
            return "red"
        if self.due_date <= today + timedelta(days=DUE_SOON_DAYS):
            return "yellow"
        return "green"


class DeadlineReminder(models.Model):
    """One sent reminder for a task, person, and due date.

    Keeping this row stops the same reminder from being emailed again
    the next time the reminder command runs.
    """

    class Kind(models.TextChoices):
        DUE_DATE = "due_date", "Due date"
        IN_3_DAYS = "in_3_days", "3 days before"
        IN_2_DAYS = "in_2_days", "2 days before"
        IN_1_DAY = "in_1_day", "1 day before"
        DUE_TODAY = "due_today", "Due today"
        DUE_SOON = "due_soon", "Due soon"
        OVERDUE = "overdue", "Overdue"

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="deadline_reminders")
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="deadline_reminders",
    )
    kind = models.CharField(max_length=20, choices=Kind.choices)
    due_date = models.DateField()
    sent_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["task", "recipient", "kind", "due_date"],
                name="unique_deadline_reminder",
            ),
        ]

    def __str__(self):
        return f"{self.kind} for {self.recipient} on {self.task}"


class TaskAssignment(models.Model):
    task = models.ForeignKey(
        Task,
        on_delete=models.CASCADE,
        related_name="assignments",
    )
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="task_assignments",
    )
    claimed_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["claimed_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["task", "assignee"], name="unique_claim_per_task"
            ),
        ]

    def __str__(self):
        return f"{self.assignee} on {self.task}"

class TaskMessage(models.Model):
    task = models.ForeignKey(
        Task,
        on_delete=models.CASCADE,
        related_name="messages",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="task_messages",
    )
    body = models.TextField(max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]

    def __str__(self):
        return f"Message on {self.task} by {self.author}"