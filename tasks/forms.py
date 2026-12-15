from django import forms
from django.core.validators import RegexValidator
from django.db.models import Count
from django.db.models.functions import Lower

from .models import Category, Task, TaskMessage


class TimeReportFilterForm(forms.Form):
    employee = forms.ChoiceField(required=False, widget=forms.Select(attrs={"class": "form-select"}))
    task = forms.ChoiceField(required=False, widget=forms.Select(attrs={"class": "form-select"}))

    def __init__(self, *args, assignments, **kwargs):
        super().__init__(*args, **kwargs)
        # Both lists come from the manager's assignments, even when a filter is on.
        employees = assignments.values_list("assignee_id", "assignee__username")
        tasks = assignments.values_list("task_id", "task__title", "task__due_date")

        self.fields["employee"].choices = [("", "All employees")] + list(
            employees.order_by("assignee__username").distinct()
        )
        # Weekly tasks can have the same title but different due dates.
        self.fields["task"].choices = [("", "All tasks")] + [
            (pk, f"{title} (due {due_date}, #{pk})")
            for pk, title, due_date in tasks.order_by("task__title", "-task__due_date", "task_id").distinct()
        ]


class TaskForm(forms.ModelForm):
    class Meta:
        model = Task
        fields = ["title", "description", "due_date", "employees_needed", "is_priority", "categories", "repeats_weekly"]
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-control"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 4}),
            "due_date": forms.DateInput(
                format="%Y-%m-%d", attrs={"type": "date", "class": "form-control"}
            ),
            "employees_needed": forms.NumberInput(
                attrs={"min": 1, "class": "form-control"}
            ),
            "categories": forms.CheckboxSelectMultiple(),
            "is_priority": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }
        help_texts = {
            "employees_needed": "Total number of people needed for this task.",
            "categories": "Optional. Click a category to add or remove it. The most-used ones are first.",
            "is_priority": "Priority tasks are shown first in task lists.",
            "repeats_weekly": "Create the next weekly task once this task is complete.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Most-used categories come first. Ties are alphabetical.
        self.fields["categories"].queryset = Category.objects.annotate(
            task_count=Count("tasks")
        ).order_by("-task_count", Lower("name"))

    def clean_employees_needed(self):
        employees_needed = self.cleaned_data["employees_needed"]
        if self.instance.pk:
            assigned_count = self.instance.assignments.count()
            if employees_needed < assigned_count:
                raise forms.ValidationError(
                    "This task already has %(count)s assigned people. The number needed cannot be lower.",
                    params={"count": assigned_count},
                )
        return employees_needed


class CategoryForm(forms.ModelForm):
    color = forms.CharField(
        required=False,
        max_length=7,
        validators=[
            RegexValidator(r"^#[0-9A-Fa-f]{6}$", "Enter a color like #2E7D32, or leave it blank.")
        ],
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "#2E7D32"}),
        help_text="Optional hex color for the calendar.",
    )
    tasks = forms.ModelMultipleChoiceField(
        queryset=Task.objects.none(),
        required=False,
        widget=forms.CheckboxSelectMultiple(attrs={"class": "form-check-input"}),
        label="Tasks in this category",
    )

    class Meta:
        model = Category
        fields = ["name", "color"]
        widgets = {"name": forms.TextInput(attrs={"class": "form-control"})}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        # Managers can only change their own tasks, so only those are offered.
        if user is not None:
            self.fields["tasks"].queryset = Task.objects.filter(
                created_by=user, is_archived=False
            ).order_by("due_date", "pk")
        if self.instance.pk:
            self.fields["tasks"].initial = self.fields["tasks"].queryset.filter(
                categories=self.instance
            )
            others = self.instance.tasks.all()
            if user is not None:
                others = others.exclude(created_by=user)
            self.other_task_count = others.count()
        else:
            self.other_task_count = 0

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        duplicates = Category.objects.filter(name__iexact=name)
        if self.instance.pk:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise forms.ValidationError("A category with this name already exists.")
        return name

    def save(self, commit=True):
        category = super().save(commit=commit)
        if commit:
            self._save_tasks(category)
        return category

    def _save_tasks(self, category):
        chosen = self.cleaned_data.get("tasks")
        if chosen is None:
            return
        offered = self.fields["tasks"].queryset
        category.tasks.add(*chosen)
        category.tasks.remove(*offered.exclude(pk__in=[task.pk for task in chosen]))


class TaskMessageForm(forms.ModelForm):
    class Meta:
        model = TaskMessage
        fields = ["body"]
        widgets = {
            "body": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 3,
                "maxlength": 2000,
            }),
        }

    def clean_body(self):
        body = self.cleaned_data["body"].strip()
        if not body:
            raise forms.ValidationError("Message cannot be blank.")
        return body