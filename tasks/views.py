import re
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib import messages
from django.http import FileResponse, HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from notifications.models import Notification, push
from . import emails
from .forms import TaskForm, TaskTemplateForm
from .models import (Tag, Task, TaskAttachment, TaskComment, TaskGroup,
                     TaskSubitem, TaskTemplate, TaskTimeEntry, log_task_action)

MENTION_RE = re.compile(r"@(\w+)")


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


def _format_duration(seconds):
    hours, rem = divmod(seconds, 3600)
    minutes = rem // 60
    if hours:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"


def _log_edit_diff(task, actor, before, previous_owner_id):
    changes = []
    if before["title"] != task.title:
        changes.append(f'título a "{task.title}"')
    if before["priority"] != task.get_priority_display():
        changes.append(f"prioridad a {task.get_priority_display()}")
    if before["status"] != task.get_status_display():
        changes.append(f"estado a {task.get_status_display()}")
    if before["due_date"] != task.due_date:
        due = (timezone.localtime(task.due_date).strftime("%d/%m/%Y %H:%M")
               if task.due_date else "sin fecha")
        changes.append(f"fecha límite a {due}")
    if task.owner_id != previous_owner_id:
        changes.append(f"responsable a {task.owner.get_full_name() or task.owner.username}")
    if changes:
        log_task_action(task, actor, "Actualizó " + "; ".join(changes))


def _board_context(user, tag_id=None):
    tasks = Task.objects.filter(owner=user)
    if tag_id:
        tasks = tasks.filter(tags__id=tag_id)
    return {
        "priority_tasks": tasks.filter(status=Task.Status.PENDIENTE).order_by("priority", "due_date"),
        "in_progress_tasks": tasks.filter(status=Task.Status.EN_PROGRESO).order_by("due_date"),
        "completed_tasks": tasks.filter(status=Task.Status.COMPLETADA).order_by("-completed_at")[:15],
        "board_user": user,
        "editable": True,
        "active_tag": int(tag_id) if tag_id else None,
        "tag_qs": f"?tag={tag_id}" if tag_id else "",
    }


@login_required
def board(request):
    context = _board_context(request.user, request.GET.get("tag"))
    context["all_tags"] = Tag.objects.filter(tasks__owner=request.user).distinct()
    context["templates"] = TaskTemplate.objects.all()
    return render(request, "tasks/board.html", context)


GANTT_DAY_PX = 28


@login_required
def gantt(request):
    """Cronograma: barras por fecha de inicio/límite, con aviso de bloqueo
    por dependencias sin completar."""
    can_manage_team = request.user.profile.can_manage_team
    scope = request.GET.get("scope", "mine")
    if scope == "team" and can_manage_team:
        owners = list(request.user.profile.visible_users())
    else:
        scope = "mine"
        owners = [request.user]

    tasks = (Task.objects.filter(owner__in=owners, due_date__isnull=False)
             .exclude(status=Task.Status.PROPUESTA)
             .select_related("owner").prefetch_related("depends_on")
             .order_by("due_date"))

    context = {"rows": [], "days": [], "scope": scope, "can_manage_team": can_manage_team}
    if not tasks:
        return render(request, "tasks/gantt.html", context)

    today = timezone.localdate()
    starts = [(t.start_date or t.due_date.date()) for t in tasks]
    ends = [t.due_date.date() for t in tasks]
    range_start = min(starts + [today - timedelta(days=7)])
    range_end = max(ends + [today + timedelta(days=14)])
    range_end = min(range_end, range_start + timedelta(days=90))
    total_days = (range_end - range_start).days + 1

    days, cursor = [], range_start
    for _ in range(total_days):
        days.append({"date": cursor, "is_today": cursor == today})
        cursor += timedelta(days=1)

    rows = []
    for t in tasks:
        start = t.start_date or t.due_date.date()
        end = t.due_date.date()
        if end < start:
            start, end = end, start
        start = max(start, range_start)
        end = min(end, range_end)
        offset_days = (start - range_start).days
        span_days = (end - start).days + 1
        rows.append({
            "task": t,
            "offset_px": offset_days * GANTT_DAY_PX,
            "width_px": max(span_days * GANTT_DAY_PX, GANTT_DAY_PX),
            "blocked": t.unmet_dependencies().exists(),
        })

    context.update({"rows": rows, "days": days, "day_px": GANTT_DAY_PX,
                    "total_width_px": total_days * GANTT_DAY_PX})
    return render(request, "tasks/gantt.html", context)


@login_required
def templates(request):
    """Gestión de plantillas de tareas: cualquiera puede usarlas, solo su
    creador (o staff) puede borrarlas."""
    if request.method == "POST":
        form = TaskTemplateForm(request.POST)
        if form.is_valid():
            template = form.save(commit=False)
            template.created_by = request.user
            template.save()
            for line in form.cleaned_data["items_text"].splitlines():
                line = line.strip()
                if line:
                    template.items.create(text=line[:300], order=template.items.count())
            messages.success(request, f'Plantilla "{template.name}" creada.')
            return redirect("tasks:templates")
    else:
        form = TaskTemplateForm()
    items = TaskTemplate.objects.select_related("created_by").prefetch_related("items")
    return render(request, "tasks/templates.html", {"form": form, "items": items})


@login_required
def template_delete(request, pk):
    template = get_object_or_404(TaskTemplate, pk=pk)
    if template.created_by_id != request.user.pk and not request.user.is_staff:
        return HttpResponseForbidden()
    if request.method == "POST":
        template.delete()
        messages.success(request, "Plantilla eliminada.")
    return redirect("tasks:templates")


@login_required
def template_apply(request, pk):
    """Crea una tarea (con su checklist) a partir de la plantilla, para el
    usuario actual."""
    template = get_object_or_404(TaskTemplate, pk=pk)
    if request.method == "POST":
        task = template.apply(owner=request.user, assigned_by=request.user)
        messages.success(request, f'Tarea "{task.title}" creada desde la plantilla.')
        return redirect("tasks:detail", pk=task.pk)
    return redirect("tasks:board")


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
            form.save_m2m()
            if task.owner == request.user:
                log_task_action(task, request.user, "Creó la tarea")
            else:
                log_task_action(task, request.user,
                                f"Creó la tarea y la asignó a {task.owner.get_full_name() or task.owner.username}")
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
        before = {"title": task.title, "priority": task.get_priority_display(),
                 "status": task.get_status_display(), "due_date": task.due_date}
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
            form.save_m2m()
            if updated.status == Task.Status.COMPLETADA and updated.completed_at is None:
                updated.mark_completed()
            else:
                updated.sync_group_status()
            _log_edit_diff(updated, request.user, before, previous_owner_id)
            if updated.owner_id != previous_owner_id and updated.owner != request.user:
                emails.notify_assignment(updated)
                push(updated.owner, Notification.Kind.ASIGNADA,
                     f"{request.user.get_full_name() or request.user.username} "
                     f"te asignó: {updated.title}", ref_id=updated.pk, url="/tareas/")
            if request.POST.get("source") == "detail":
                # Volver a la página de detalle en vez de intentar refrescar
                # #board-columns, que no existe fuera del tablero.
                resp = HttpResponse(status=204)
                resp["HX-Redirect"] = reverse("tasks:detail", args=[updated.pk])
                return resp
            if request.htmx:
                return render(request, "tasks/partials/board_columns.html",
                              _board_context(request.user))
            return redirect("tasks:board")
    else:
        form = TaskForm(instance=task, user=request.user)
    return render(request, "tasks/partials/task_form.html",
                  {"form": form, "action": "edit", "task": task,
                   "source": request.GET.get("source", "board")})


@login_required
def set_status(request, pk, status):
    task = get_object_or_404(Task, pk=pk)
    if not task.can_edit(request.user):
        return HttpResponseForbidden()
    if status not in Task.Status.values:
        return HttpResponseForbidden()
    context = _board_context(request.user, request.GET.get("tag"))
    if status in (Task.Status.EN_PROGRESO, Task.Status.COMPLETADA):
        blockers = task.unmet_dependencies()
        if blockers.exists():
            names = ", ".join(b.title for b in blockers)
            context["blocked_warning"] = (
                f'"{task.title}" sigue bloqueada: depende de {names}.')
            return render(request, "tasks/partials/board_columns.html", context)
    if status == Task.Status.COMPLETADA:
        task.mark_completed()
    else:
        task.status = status
        task.completed_at = None
        task.save()
        task.sync_group_status()
    log_task_action(task, request.user, f"Cambió estado a {task.get_status_display()}")
    return render(request, "tasks/partials/board_columns.html", context)


@login_required
def time_start(request, pk):
    task = get_object_or_404(Task, pk=pk)
    if not _can_view_task(request.user, task):
        return HttpResponseForbidden()
    if request.method == "POST":
        # Solo un cronómetro activo por persona a la vez: cierra cualquier otro.
        TaskTimeEntry.objects.filter(user=request.user, ended_at__isnull=True).update(
            ended_at=timezone.now())
        TaskTimeEntry.objects.create(task=task, user=request.user, started_at=timezone.now())
    return redirect("tasks:detail", pk=pk)


@login_required
def time_stop(request, pk):
    task = get_object_or_404(Task, pk=pk)
    if not _can_view_task(request.user, task):
        return HttpResponseForbidden()
    if request.method == "POST":
        entry = task.running_time_entry(request.user)
        if entry:
            entry.ended_at = timezone.now()
            entry.save(update_fields=["ended_at"])
    return redirect("tasks:detail", pk=pk)


@login_required
def delete(request, pk):
    task = get_object_or_404(Task, pk=pk)
    if not task.can_edit(request.user):
        return HttpResponseForbidden()
    if request.method == "POST":
        task.soft_delete()  # va a la papelera, no se borra de una vez
        log_task_action(task, request.user, "Eliminó la tarea (papelera)")
    return render(request, "tasks/partials/board_columns.html",
                 _board_context(request.user, request.GET.get("tag")))


@login_required
def trash(request):
    """Papelera: tareas eliminadas en los últimos 30 días, con opción de restaurar."""
    cutoff = timezone.now() - timedelta(days=30)
    items = (Task.all_objects.filter(owner=request.user, deleted_at__isnull=False,
                                     deleted_at__gte=cutoff)
             .order_by("-deleted_at"))
    return render(request, "tasks/trash.html", {"items": items})


@login_required
def restore(request, pk):
    task = get_object_or_404(Task.all_objects, pk=pk, owner=request.user, deleted_at__isnull=False)
    if request.method == "POST":
        task.restore()
        log_task_action(task, request.user, "Restauró la tarea desde la papelera")
        messages.success(request, f'"{task.title}" restaurada.')
    return redirect("tasks:trash")


@login_required
def purge(request, pk):
    """Elimina definitivamente (sin vuelta atrás) desde la papelera."""
    task = get_object_or_404(Task.all_objects, pk=pk, owner=request.user, deleted_at__isnull=False)
    if request.method == "POST":
        task.delete()
        messages.success(request, "Tarea eliminada definitivamente.")
    return redirect("tasks:trash")


def _can_view_task(user, task):
    return (user.pk in (task.owner_id, task.assigned_by_id)
            or task.owner in user.profile.visible_users())


@login_required
def detail(request, pk):
    """Página de la tarea: datos completos e hilo de comentarios con @menciones."""
    task = get_object_or_404(Task.objects.select_related("owner", "assigned_by"), pk=pk)
    if not _can_view_task(request.user, task):
        return HttpResponseForbidden()
    if request.method == "POST":
        text = request.POST.get("text", "").strip()
        if text:
            comment = TaskComment.objects.create(task=task, author=request.user, text=text[:2000])
            _notify_mentions(request, task, comment)
        return redirect("tasks:detail", pk=pk)
    comments = task.comments.select_related("author")
    return render(request, "tasks/detail.html", {
        "task": task, "comments": comments,
        "attachments": task.attachments.select_related("uploaded_by"),
        "subitems": task.subitems.all(),
        "can_edit": task.can_edit(request.user),
        "max_upload_mb": settings.MAX_UPLOAD_SIZE_MB,
        "audit_logs": task.audit_logs.select_related("actor")[:30],
        "total_time_label": _format_duration(task.total_time_seconds()),
        "running_entry": task.running_time_entry(request.user),
    })


@login_required
def subitem_add(request, pk):
    task = get_object_or_404(Task, pk=pk)
    if not _can_view_task(request.user, task):
        return HttpResponseForbidden()
    if request.method == "POST":
        text = request.POST.get("text", "").strip()
        if text:
            last_order = task.subitems.count()
            TaskSubitem.objects.create(task=task, text=text[:300], order=last_order)
    return redirect("tasks:detail", pk=pk)


@login_required
def subitem_toggle(request, pk):
    item = get_object_or_404(TaskSubitem.objects.select_related("task"), pk=pk)
    if not _can_view_task(request.user, item.task):
        return HttpResponseForbidden()
    if request.method == "POST":
        item.done = not item.done
        item.save(update_fields=["done"])
    return redirect("tasks:detail", pk=item.task_id)


@login_required
def subitem_delete(request, pk):
    item = get_object_or_404(TaskSubitem.objects.select_related("task"), pk=pk)
    if not item.task.can_edit(request.user):
        return HttpResponseForbidden()
    task_id = item.task_id
    if request.method == "POST":
        item.delete()
    return redirect("tasks:detail", pk=task_id)


@login_required
def attachment_upload(request, pk):
    task = get_object_or_404(Task, pk=pk)
    if not _can_view_task(request.user, task):
        return HttpResponseForbidden()
    if request.method == "POST" and request.FILES.get("file"):
        f = request.FILES["file"]
        if f.size > settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024:
            messages.error(request, f"El archivo supera el límite de {settings.MAX_UPLOAD_SIZE_MB} MB.")
        else:
            TaskAttachment.objects.create(task=task, file=f, uploaded_by=request.user)
    return redirect("tasks:detail", pk=pk)


@login_required
def attachment_download(request, pk):
    attachment = get_object_or_404(TaskAttachment.objects.select_related("task"), pk=pk)
    if not _can_view_task(request.user, attachment.task):
        return HttpResponseForbidden()
    return FileResponse(attachment.file.open("rb"), as_attachment=True,
                        filename=attachment.filename())


def _notify_mentions(request, task, comment):
    usernames = set(MENTION_RE.findall(comment.text))
    if not usernames:
        return
    me = request.user.get_full_name() or request.user.username
    for user in User.objects.filter(username__in=usernames, is_active=True).exclude(pk=request.user.pk):
        push(user, Notification.Kind.MENCION,
             f"{me} te mencionó en «{task.title}»: {comment.text[:80]}",
             url=f"/tareas/{task.pk}/")
        emails.notify_mention(task, comment, user)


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
