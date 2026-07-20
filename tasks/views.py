from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from datetime import timedelta

from . import emails
from .forms import TaskForm
from .models import Task


def _board_context(user):
    tasks = Task.objects.filter(owner=user)
    return {
        "priority_tasks": tasks.filter(status=Task.Status.PENDIENTE).order_by("priority", "due_date"),
        "in_progress_tasks": tasks.filter(status=Task.Status.EN_PROGRESO).order_by("due_date"),
        "completed_tasks": tasks.filter(status=Task.Status.COMPLETADA).order_by("-completed_at")[:15],
        "board_user": user,
        "editable": True,
    }


@login_required
def board(request):
    return render(request, "tasks/board.html", _board_context(request.user))


@login_required
def create(request):
    if request.method == "POST":
        form = TaskForm(request.POST, user=request.user)
        if form.is_valid():
            task = form.save(commit=False)
            task.owner = form.cleaned_data.get("owner") or request.user
            task.assigned_by = request.user
            task.team = getattr(task.owner.profile, "team", None)
            task.save()
            if task.owner != request.user:
                emails.notify_assignment(task)
            if request.htmx:
                return render(request, "tasks/partials/board_columns.html",
                              _board_context(request.user))
            return redirect("tasks:board")
    else:
        form = TaskForm(user=request.user)
    return render(request, "tasks/partials/task_form.html", {"form": form, "action": "create"})


@login_required
def edit(request, pk):
    task = get_object_or_404(Task, pk=pk)
    if not task.can_edit(request.user):
        return HttpResponseForbidden()
    if request.method == "POST":
        form = TaskForm(request.POST, instance=task, user=request.user)
        if form.is_valid():
            previous_owner_id = task.owner_id
            updated = form.save(commit=False)
            new_owner = form.cleaned_data.get("owner")
            if new_owner:
                updated.owner = new_owner
                updated.team = getattr(new_owner.profile, "team", None)
            if updated.due_date and updated.due_date > timezone.now():
                updated.overdue_notified = False  # reprogramada: puede volver a avisar
            updated.save()
            if updated.status == Task.Status.COMPLETADA and updated.completed_at is None:
                updated.mark_completed()
            if updated.owner_id != previous_owner_id and updated.owner != request.user:
                emails.notify_assignment(updated)
            if request.htmx:
                return render(request, "tasks/partials/board_columns.html",
                              _board_context(request.user))
            return redirect("tasks:board")
    else:
        form = TaskForm(instance=task, user=request.user)
    return render(request, "tasks/partials/task_form.html",
                  {"form": form, "action": "edit", "task": task})


@login_required
def set_status(request, pk, status):
    task = get_object_or_404(Task, pk=pk)
    if not task.can_edit(request.user):
        return HttpResponseForbidden()
    if status not in Task.Status.values:
        return HttpResponseForbidden()
    if status == Task.Status.COMPLETADA:
        task.mark_completed()
    else:
        task.status = status
        task.completed_at = None
        task.save()
    return render(request, "tasks/partials/board_columns.html", _board_context(request.user))


@login_required
def delete(request, pk):
    task = get_object_or_404(Task, pk=pk)
    if not task.can_edit(request.user):
        return HttpResponseForbidden()
    if request.method == "POST":
        task.delete()
    return render(request, "tasks/partials/board_columns.html", _board_context(request.user))


@login_required
def history(request):
    logs = (request.user.completion_logs
            .select_related("task")
            .order_by("-completed_at"))
    days = {}
    for log in logs:
        day = timezone.localtime(log.completed_at).date()
        days.setdefault(day, []).append(log)
    return render(request, "tasks/history.html", {"days": days})


@login_required
def reminders(request):
    window = timedelta(minutes=getattr(settings, "REMINDER_WINDOW_MINUTES", 60))
    now = timezone.now()
    due_soon = (Task.objects
                .filter(owner=request.user, due_date__isnull=False,
                        due_date__gte=now, due_date__lte=now + window)
                .exclude(status=Task.Status.COMPLETADA))
    overdue = (Task.objects
               .filter(owner=request.user, due_date__isnull=False, due_date__lt=now)
               .exclude(status=Task.Status.COMPLETADA))
    return JsonResponse({
        "due_soon": [{"id": t.pk, "title": t.title,
                      "due": timezone.localtime(t.due_date).strftime("%d/%m %H:%M")}
                     for t in due_soon],
        "overdue": [{"id": t.pk, "title": t.title,
                     "due": timezone.localtime(t.due_date).strftime("%d/%m %H:%M")}
                    for t in overdue],
    })
