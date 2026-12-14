from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Avg, Count, F, Q, Sum
from django.shortcuts import render
from django.views.decorators.http import require_safe

from .forms import TimeReportFilterForm
from .models import TaskAssignment
from .views import _require_approved_manager


def format_elapsed(duration):
    if duration is None or duration.total_seconds() < 0:
        return "—"

    # Keep all the hours when an assignment lasts more than a day.
    seconds = round(duration.total_seconds())
    if seconds == 0 and duration.total_seconds() > 0:
        return "<1s"
    hours, rest = divmod(seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    parts = []
    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}m")
    if seconds or not parts:
        parts.append(f"{seconds}s")
    return " ".join(parts)


@login_required
@require_safe
def time_report(request):
    _require_approved_manager(request.user)
    assignments = TaskAssignment.objects.filter(task__created_by=request.user)
    form = TimeReportFilterForm(request.GET, assignments=assignments)
    if form.is_valid():
        if form.cleaned_data["employee"]:
            assignments = assignments.filter(assignee_id=form.cleaned_data["employee"])
        if form.cleaned_data["task"]:
            assignments = assignments.filter(task_id=form.cleaned_data["task"])
    else:
        assignments = assignments.none()

    # Calculate each employee's numbers before splitting the details into pages.
    # Only an employee's own finish time can tell us how long their part took.
    elapsed = F("completed_at") - F("claimed_at")
    valid_times = Q(completed_at__gte=F("claimed_at"))
    summary = (
        assignments.values("assignee__username")
        .annotate(
            assigned=Count("pk"),
            completed=Count("completed_at"),
            total=Sum(elapsed, filter=valid_times),
            average=Avg(elapsed, filter=valid_times),
        )
        .order_by("assignee__username")
    )
    for employee in summary:
        employee["total"] = format_elapsed(employee["total"])
        employee["average"] = format_elapsed(employee["average"])

    details = assignments.select_related("task", "assignee").order_by("-claimed_at", "-pk")
    page = Paginator(details, 10).get_page(request.GET.get("page"))
    for assignment in page:
        if assignment.completed_at:
            assignment.elapsed = format_elapsed(assignment.completed_at - assignment.claimed_at)

    filters = request.GET.copy()
    filters.pop("page", None)
    return render(request, "tasks/time_report.html", {
        "form": form,
        "summary": summary,
        "page_obj": page,
        "filter_query": filters.urlencode(),
    })
