from django.contrib import messages
from django.contrib.auth import authenticate
from django.contrib.auth import login as auth_login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db.models import Q
from django.http import HttpResponseForbidden
from datetime import timedelta

from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme

from agenda.services import build_agenda_context
from notifications.models import Notification, push
from tasks import emails
from tasks.forms import ProposeForm
from tasks.models import Task
from .forms import AbsenceForm, PulseCheckInForm
from .models import Absence, PulseCheckIn
from .twofactor import generate_secret, provisioning_uri, qr_svg, verify_code


def login_view(request):
    error = False
    if request.method == "POST":
        username = request.POST.get("username", "")
        password = request.POST.get("password", "")
        user = authenticate(request, username=username, password=password)
        if user is not None:
            profile = getattr(user, "profile", None)
            if profile and profile.two_factor_enabled:
                request.session["2fa_user_id"] = user.pk
                request.session["2fa_backend"] = user.backend
                return redirect("verify_2fa")
            auth_login(request, user)
            next_url = request.GET.get("next")
            if next_url and url_has_allowed_host_and_scheme(
                    next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
                return redirect(next_url)
            return redirect(reverse("dashboard:home"))
        error = True
    return render(request, "accounts/login.html", {"error": error})


def verify_2fa_view(request):
    user_id = request.session.get("2fa_user_id")
    if not user_id:
        return redirect("login")
    target = get_object_or_404(User, pk=user_id, is_active=True)
    error = False
    if request.method == "POST":
        code = request.POST.get("code", "")
        if verify_code(target.profile.two_factor_secret, code):
            backend = request.session.pop("2fa_backend",
                                          "django.contrib.auth.backends.ModelBackend")
            del request.session["2fa_user_id"]
            target.backend = backend
            auth_login(request, target)
            return redirect("dashboard:home")
        error = True
    return render(request, "accounts/verify_2fa.html",
                  {"error": error, "target_username": target.username})


@login_required
def security_settings(request):
    """Activar/desactivar verificación en dos pasos (TOTP) para la cuenta propia."""
    profile = request.user.profile
    error = None
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "confirm_setup" and not profile.two_factor_enabled:
            secret = request.session.get("pending_2fa_secret")
            code = request.POST.get("code", "")
            if secret and verify_code(secret, code):
                profile.two_factor_secret = secret
                profile.two_factor_enabled = True
                profile.save(update_fields=["two_factor_secret", "two_factor_enabled"])
                del request.session["pending_2fa_secret"]
                messages.success(request, "Verificación en dos pasos activada.")
                return redirect("security")
            error = "Código incorrecto, intenta de nuevo."
        elif action == "disable" and profile.two_factor_enabled:
            code = request.POST.get("code", "")
            if verify_code(profile.two_factor_secret, code):
                profile.two_factor_secret = ""
                profile.two_factor_enabled = False
                profile.save(update_fields=["two_factor_secret", "two_factor_enabled"])
                messages.success(request, "Verificación en dos pasos desactivada.")
                return redirect("security")
            error = "Código incorrecto."
        elif action == "restart_setup":
            request.session["pending_2fa_secret"] = generate_secret()

    qr = setup_secret = None
    if not profile.two_factor_enabled:
        if "pending_2fa_secret" not in request.session:
            request.session["pending_2fa_secret"] = generate_secret()
        setup_secret = request.session["pending_2fa_secret"]
        qr = qr_svg(provisioning_uri(request.user, setup_secret))

    return render(request, "accounts/security.html", {
        "profile": profile, "qr": qr, "setup_secret": setup_secret, "error": error,
    })


@login_required
def absences(request):
    """Registrar ausencias/vacaciones propias y ver las del equipo visible,
    para no agendar reuniones encima."""
    if request.method == "POST":
        form = AbsenceForm(request.POST)
        if form.is_valid():
            absence = form.save(commit=False)
            if absence.end_date < absence.start_date:
                form.add_error("end_date", "Debe ser igual o posterior a la fecha de inicio.")
            else:
                absence.user = request.user
                absence.save()
                messages.success(request, "Ausencia registrada.")
                return redirect("accounts:absences")
    else:
        form = AbsenceForm()
    mine = Absence.objects.filter(user=request.user)
    team = (Absence.objects.filter(user__in=request.user.profile.visible_users(),
                                   end_date__gte=timezone.localdate())
           .exclude(user=request.user).select_related("user").order_by("start_date"))
    return render(request, "accounts/absences.html", {"form": form, "mine": mine, "team": team})


@login_required
def absence_delete(request, pk):
    absence = get_object_or_404(Absence, pk=pk, user=request.user)
    if request.method == "POST":
        absence.delete()
        messages.success(request, "Ausencia eliminada.")
    return redirect("accounts:absences")


@login_required
def pulse(request):
    """Check-in semanal de pulso de equipo: ánimo + carga percibida. Cada
    quien llena el suyo una vez por semana; los superiores ven el resumen
    de su equipo visible."""
    today = timezone.localdate()
    week_start = today - timedelta(days=today.weekday())
    existing = PulseCheckIn.objects.filter(user=request.user, week_start=week_start).first()
    if request.method == "POST" and not existing:
        form = PulseCheckInForm(request.POST)
        if form.is_valid():
            checkin = form.save(commit=False)
            checkin.user = request.user
            checkin.week_start = week_start
            checkin.save()
            messages.success(request, "¡Gracias por tu check-in de esta semana!")
            return redirect("accounts:pulse")
    else:
        form = PulseCheckInForm()
    team_checkins = None
    if request.user.profile.can_manage_team:
        team_checkins = (PulseCheckIn.objects.filter(
            user__in=request.user.profile.visible_users(), week_start=week_start)
            .exclude(user=request.user).select_related("user"))
    return render(request, "accounts/pulse.html", {
        "form": form, "existing": existing, "week_start": week_start,
        "team_checkins": team_checkins,
    })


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
