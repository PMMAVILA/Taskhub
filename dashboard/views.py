from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.http import HttpResponseForbidden
from django.shortcuts import render
from django.utils import timezone

from rewards import services as rewards_services
from tasks.models import Task, TaskCompletionLog


def home(request):
    if not request.user.is_authenticated:
        return render(request, "accounts/login.html", {"form": AuthenticationForm()})
    my_tasks = Task.objects.filter(owner=request.user)
    today = timezone.localdate()
    context = {
        "pending_count": my_tasks.filter(status=Task.Status.PENDIENTE).count(),
        "in_progress_count": my_tasks.filter(status=Task.Status.EN_PROGRESO).count(),
        "completed_today": my_tasks.filter(status=Task.Status.COMPLETADA,
                                           completed_at__date=today).count(),
        "overdue": [t for t in my_tasks.exclude(
            status__in=[Task.Status.COMPLETADA, Task.Status.PROPUESTA]) if t.is_overdue],
        "next_due": (my_tasks.exclude(
                        status__in=[Task.Status.COMPLETADA, Task.Status.PROPUESTA])
                     .filter(due_date__isnull=False, due_date__gte=timezone.now())
                     .order_by("due_date")[:5]),
    }
    return render(request, "dashboard/home.html", context)


@login_required
def team_board(request):
    profile = request.user.profile
    members = (profile.visible_users()
               .exclude(pk=request.user.pk)
               .select_related("profile", "profile__team")
               .order_by("profile__team__name", "username"))
    boards = []
    for member in members:
        tasks = Task.objects.filter(owner=member)
        boards.append({
            "member": member,
            "priority_tasks": tasks.filter(status=Task.Status.PENDIENTE),
            "in_progress_tasks": tasks.filter(status=Task.Status.EN_PROGRESO),
            "completed_tasks": tasks.filter(status=Task.Status.COMPLETADA)[:8],
        })
    return render(request, "dashboard/team_board.html", {"boards": boards})


@login_required
def reports(request):
    """Productividad semanal del equipo; solo para superiores."""
    if not request.user.profile.is_superior:
        return HttpResponseForbidden("Solo disponible para superiores.")

    prev_week = request.GET.get("semana") == "anterior"
    today = timezone.localdate()
    week_start = today - timedelta(days=today.weekday())
    if prev_week:
        week_start -= timedelta(days=7)
    week_end = week_start + timedelta(days=7)

    rows = []
    for member in request.user.profile.visible_users().select_related("profile", "profile__team"):
        logs = [log for log in TaskCompletionLog.objects.filter(user=member).select_related("task")
                if week_start <= timezone.localtime(log.completed_at).date() < week_end]
        on_time = sum(1 for log in logs
                      if not log.task.due_date or log.completed_at <= log.task.due_date)
        open_tasks = Task.objects.filter(owner=member).exclude(
            status__in=[Task.Status.COMPLETADA, Task.Status.PROPUESTA])
        rows.append({
            "member": member,
            "completed": len(logs),
            "points": sum(rewards_services._log_points(log) for log in logs),
            "on_time_pct": round(100 * on_time / len(logs)) if logs else None,
            "overdue_now": sum(1 for t in open_tasks if t.is_overdue),
            "in_progress": open_tasks.filter(status=Task.Status.EN_PROGRESO).count(),
            "streak": rewards_services.current_streak(member),
        })
    rows.sort(key=lambda r: r["points"], reverse=True)

    return render(request, "dashboard/reports.html", {
        "rows": rows, "week_start": week_start,
        "week_end": week_end - timedelta(days=1), "prev_week": prev_week,
    })
