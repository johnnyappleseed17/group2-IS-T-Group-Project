import csv

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_safe

from accounts.models import UserProfile
from .models import Task, TaskAssignment


def _require_history_role(user):
    """Return the person's role, or block them if they can't see a history."""
    try:
        profile = user.profile
    except UserProfile.DoesNotExist:
        raise PermissionDenied("You are not on an approved account.")

    if not profile.is_approved or profile.role not in UserProfile.Role.values:
        raise PermissionDenied("You need an approved account.")
    return profile.role


def _archived_tasks(user):
    """A manager's history: the tasks they archived."""
    return (
        Task.objects.filter(created_by=user, is_archived=True)
        .prefetch_related("categories")
        .order_by("-archived_at", "-pk")
    )


def _finished_assignments(user):
    """An employee's history: the tasks they finished."""
    return (
        TaskAssignment.objects.filter(assignee=user)
        .filter(Q(completed_at__isnull=False) | Q(task__completed_at__isnull=False))
        .select_related("task")
        .prefetch_related("task__categories")
        .order_by("-claimed_at", "-pk")
    )


def _finished_on(assignment):
    """The local date this person's part was finished."""
    return timezone.localdate(assignment.completed_at or assignment.task.completed_at)


def _manager_summary(user):
    # Accepted tasks can't be archived, so completed tasks are counted from
    # everything the manager created and not only from the archive.
    created = Task.objects.filter(created_by=user).prefetch_related("assignments")
    return [
        ("Tasks completed", sum(task.is_finished for task in created)),
        ("Tasks archived", sum(task.is_archived for task in created)),
        ("Tasks created", len(created)),
    ]


def _employee_summary(user):
    today = timezone.localdate()
    finished = [
        (_finished_on(assignment), assignment.task.due_date)
        for assignment in _finished_assignments(user).prefetch_related(None)
    ]
    return [
        ("Tasks completed", len(finished)),
        (
            "Completed this month",
            sum((day.year, day.month) == (today.year, today.month) for day, _ in finished),
        ),
        ("Finished on time", sum(day <= due for day, due in finished)),
    ]


@login_required
@require_safe
def task_history(request):
    if _require_history_role(request.user) == UserProfile.Role.MANAGER:
        tasks = _archived_tasks(request.user)
        page_obj = Paginator(tasks, 10).get_page(request.GET.get("page"))
        return render(
            request,
            "tasks/archived_tasks.html",
            {
                "tasks": page_obj.object_list,
                "page_obj": page_obj,
                "summary": _manager_summary(request.user),
            },
        )

    assignments = _finished_assignments(request.user)
    page_obj = Paginator(assignments, 10).get_page(request.GET.get("page"))
    return render(
        request,
        "tasks/task_history.html",
        {
            "assignments": page_obj.object_list,
            "page_obj": page_obj,
            "summary": _employee_summary(request.user),
        },
    )


def _csv_text(value):
    """Stop Excel from running text like "=1+1" as a formula."""
    if value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def _task_columns(task):
    return [
        _csv_text(task.title),
        _csv_text(task.description),
        _csv_text(", ".join(category.name for category in task.categories.all())),
        "Yes" if task.is_priority else "No",
        task.due_date.isoformat(),
    ]


@login_required
@require_safe
def task_history_csv(request):
    """Download every row of the person's own history, not only the current page."""
    role = _require_history_role(request.user)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    filename = f"task-history-{timezone.localdate().isoformat()}.csv"
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response.write("\ufeff")  # Lets Excel read accents and symbols correctly.
    writer = csv.writer(response)
    columns = ["Task", "Description", "Categories", "Priority", "Due date"]

    if role == UserProfile.Role.MANAGER:
        writer.writerow(columns + ["Archived on"])
        for task in _archived_tasks(request.user):
            archived_on = timezone.localdate(task.archived_at) if task.archived_at else ""
            writer.writerow(_task_columns(task) + [archived_on])
    else:
        writer.writerow(columns + ["Accepted on", "Completed on"])
        for assignment in _finished_assignments(request.user):
            writer.writerow(
                _task_columns(assignment.task)
                + [timezone.localdate(assignment.claimed_at), _finished_on(assignment)]
            )
    return response