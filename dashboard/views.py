from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.shortcuts import render
from django.utils import timezone

from tasks.models import Task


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
        "overdue": [t for t in my_tasks.exclude(status=Task.Status.COMPLETADA) if t.is_overdue],
        "next_due": (my_tasks.exclude(status=Task.Status.COMPLETADA)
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
