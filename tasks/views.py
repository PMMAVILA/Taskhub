from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from notifications.models import Notification, push
from . import emails
from .forms import TaskForm
from .models import Task, TaskGroup


def _create_joint_copies(request, primary_task, extra_owners):
    """Crea una copia de la tarea para cada asistente adicional, todas
    ligadas a un mismo TaskGroup para que el estado se sincronice entre ellas."""
    if not extra_owners:
        return
    extra_owners = [u for u in extra_owners if u.pk != primary_task.owner_id]
    if not extra_owners:
        return
    group = TaskGroup.objects.create()
    primary_task.group = group
    primary_task.save(update_fields=["group"])
    me = request.user.get_full_name() or request.user.username
    for owner in extra_owners:
        sibling = Task.objects.create(
            title=primary_task.title, description=primary_task.description,
            priority=primary_task.priority, status=primary_task.status,
            due_date=primary_task.due_date, owner=owner, assigned_by=request.user,
            team=getattr(owner.profile, "team", None), group=group)
        if owner != request.user:
            emails.notify_assignment(sibling)
            push(owner, Notification.Kind.ASIGNADA,
                 f"{me} te asignó (tarea conjunta): {sibling.title}",
                 ref_id=sibling.pk, url="/tareas/")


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
                push(task.owner, Notification.Kind.ASIGNADA,
                     f"{request.user.get_full_name() or request.user.username} "
                     f"te asignó: {task.title}", ref_id=task.pk, url="/tareas/")
            _create_joint_copies(request, task, form.cleaned_data.get("also_assign_to"))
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
            else:
                updated.sync_group_status()
            if updated.owner_id != previous_owner_id and updated.owner != request.user:
                emails.notify_assignment(updated)
                push(updated.owner, Notification.Kind.ASIGNADA,
                     f"{request.user.get_full_name() or request.user.username} "
                     f"te asignó: {updated.title}", ref_id=updated.pk, url="/tareas/")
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
        task.sync_group_status()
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
def proposals(request):
    """Buzón de tareas propuestas por otros, pendientes de mi aprobación."""
    items = (Task.objects.filter(owner=request.user, status=Task.Status.PROPUESTA)
             .select_related("assigned_by").order_by("-created_at"))
    return render(request, "tasks/proposals.html", {"items": items})


@login_required
def proposal_decide(request, pk, decision):
    task = get_object_or_404(Task, pk=pk, owner=request.user,
                             status=Task.Status.PROPUESTA)
    if request.method != "POST" or decision not in ("aceptar", "rechazar"):
        return redirect("tasks:proposals")
    me = request.user.get_full_name() or request.user.username
    if decision == "aceptar":
        task.status = Task.Status.PENDIENTE
        task.save(update_fields=["status"])
        if task.assigned_by:
            push(task.assigned_by, Notification.Kind.PROPUESTA_ACEPTADA,
                 f"{me} aceptó tu propuesta: {task.title}", ref_id=task.pk)
    else:
        if task.assigned_by:
            push(task.assigned_by, Notification.Kind.PROPUESTA_RECHAZADA,
                 f"{me} rechazó tu propuesta: {task.title}")
        task.delete()
    return redirect("tasks:proposals")
