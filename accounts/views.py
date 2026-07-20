from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db.models import Q
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render

from agenda.services import build_agenda_context
from notifications.models import Notification, push
from tasks import emails
from tasks.forms import ProposeForm
from tasks.models import Task


@login_required
def people(request):
    """Buscador de perfiles."""
    query = request.GET.get("q", "").strip()
    users = (User.objects.filter(is_active=True)
             .select_related("profile", "profile__team")
             .order_by("first_name", "username"))
    if query:
        users = users.filter(Q(username__icontains=query) |
                             Q(first_name__icontains=query) |
                             Q(last_name__icontains=query) |
                             Q(profile__team__name__icontains=query))
    return render(request, "accounts/people.html", {"users": users, "query": query})


@login_required
def profile_detail(request, username):
    """Perfil público: tareas y agenda del usuario, y asignar/proponer tareas."""
    target = get_object_or_404(User.objects.select_related("profile", "profile__team"),
                               username=username, is_active=True)
    if target == request.user:
        return redirect("tasks:board")
    if target not in request.user.profile.visible_users():
        return HttpResponseForbidden("No tienes visibilidad sobre este perfil.")

    # Superior directo asigna; cualquier otro usuario propone
    is_direct_manager = target.profile.manager_id == request.user.pk

    if request.method == "POST":
        form = ProposeForm(request.POST)
        if form.is_valid():
            task = form.save(commit=False)
            task.owner = target
            task.assigned_by = request.user
            task.team = getattr(target.profile, "team", None)
            me = request.user.get_full_name() or request.user.username
            if is_direct_manager:
                task.status = Task.Status.PENDIENTE
                task.save()
                emails.notify_assignment(task)
                push(target, Notification.Kind.ASIGNADA,
                     f"{me} te asignó: {task.title}", ref_id=task.pk, url="/tareas/")
                messages.success(request, f"Tarea asignada a {target.get_full_name() or target.username}.")
            else:
                task.status = Task.Status.PROPUESTA
                task.save()
                push(target, Notification.Kind.PROPUESTA,
                     f"{me} te propone una tarea: {task.title}",
                     ref_id=task.pk, url="/tareas/propuestas/")
                messages.success(request, "Propuesta enviada: aparecerá en su tablero si la acepta.")
            return redirect("accounts:profile", username=target.username)
    else:
        form = ProposeForm()

    tasks = Task.objects.filter(owner=target)
    vista = request.GET.get("vista", "semana")
    try:
        offset = int(request.GET.get("offset", 0))
    except ValueError:
        offset = 0
    agenda_context = build_agenda_context(target, vista, offset)

    context = {
        "target": target,
        "is_direct_manager": is_direct_manager,
        "form": form,
        "priority_tasks": tasks.filter(status=Task.Status.PENDIENTE),
        "in_progress_tasks": tasks.filter(status=Task.Status.EN_PROGRESO),
        "completed_tasks": tasks.filter(status=Task.Status.COMPLETADA)[:8],
    }
    context.update(agenda_context)
    return render(request, "accounts/profile.html", context)
