from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import Task
from .views import _require_approved_manager


@login_required
@require_POST
@transaction.atomic
def task_bulk_archive(request):
    """Archive the selected tasks, with the same rules as archiving one task."""
    _require_approved_manager(request.user)
    # Go back to the list with the same filters on.
    back = reverse("tasks:my_created_tasks")
    if request.GET:
        back += "?" + request.GET.urlencode()

    # Ignore anything that could not be a task id (too many digits would crash SQLite).
    task_ids = {
        int(value) for value in request.POST.getlist("tasks")
        if value.isdecimal() and len(value) <= 18
    }
    if not task_ids:
        messages.error(request, "Select at least one task to archive.")
        return redirect(back)

    tasks = Task.objects.select_for_update().filter(
        pk__in=task_ids, created_by=request.user, is_archived=False
    )
    archived = 0
    for task in tasks:
        if not task.assignments.exists():
            task.is_archived = True
            task.archived_at = timezone.now()
            task.save(update_fields=["is_archived", "archived_at"])
            archived += 1

    skipped = len(task_ids) - archived
    if archived:
        messages.success(
            request,
            f"{archived} task{'' if archived == 1 else 's'} archived. "
            "You can restore tasks from Task History.",
        )
    if skipped == 1:
        messages.warning(
            request,
            "1 task was not archived. Someone may have accepted it, "
            "or it is no longer in your list.",
        )
    elif skipped:
        messages.warning(
            request,
            f"{skipped} tasks were not archived. Someone may have accepted them, "
            "or they are no longer in your list.",
        )
    return redirect(back)