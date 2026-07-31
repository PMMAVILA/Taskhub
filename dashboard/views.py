import csv
import json
from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db.models import Q
from django.http import HttpResponse, HttpResponseForbidden, JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.safestring import mark_safe

from agenda.services import day_data
from meetings.models import Meeting
from rewards import services as rewards_services
from tasks.automations import OVERLOAD_OVERDUE_THRESHOLD, OVERLOAD_TOTAL_THRESHOLD
from tasks.models import Task, TaskAuditLog, TaskCompletionLog


def home(request):
    if not request.user.is_authenticated:
        return render(request, "marketing/landing.html")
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
def search(request):
    """Búsqueda global (Ctrl+K): tareas visibles, personas y reuniones."""
    q = request.GET.get("q", "").strip()
    results = {"tasks": [], "people": [], "meetings": []}
    if len(q) >= 2:
        visible = request.user.profile.visible_users()
        tasks = (Task.objects.filter(Q(owner=request.user) | Q(owner__in=visible),
                                     title__icontains=q)
                 .exclude(status=Task.Status.PROPUESTA).select_related("owner")[:8])
        results["tasks"] = [
            {"title": t.title, "url": f"/tareas/{t.pk}/",
             "sub": t.owner.get_full_name() or t.owner.username} for t in tasks]

        people = (User.objects.filter(is_active=True)
                  .filter(Q(username__icontains=q) | Q(first_name__icontains=q) |
                         Q(last_name__icontains=q)).exclude(pk=request.user.pk)[:8])
        results["people"] = [
            {"title": u.get_full_name() or u.username, "url": f"/personas/{u.username}/",
             "sub": u.profile.team.name if u.profile.team else ""} for u in people]

        meetings = (Meeting.objects.filter(Q(organizer=request.user) | Q(attendees=request.user),
                                           title__icontains=q).distinct()[:8])
        results["meetings"] = [
            {"title": m.title, "url": "/agenda/",
             "sub": timezone.localtime(m.start_at).strftime("%d/%m %H:%M")} for m in meetings]
    return JsonResponse(results)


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
def team_calendar(request):
    """Agenda de varias personas del equipo lado a lado, para un mismo día."""
    try:
        offset = int(request.GET.get("offset", 0))
    except ValueError:
        offset = 0
    day = timezone.localdate() + timedelta(days=offset)

    profile = request.user.profile
    members = (profile.visible_users().select_related("profile", "profile__team")
              .order_by("profile__team__name", "username"))
    columns = [{"member": m, "data": day_data(m, day)} for m in members]

    return render(request, "dashboard/team_calendar.html", {
        "day": day, "offset": offset, "columns": columns,
        "today": timezone.localdate(),
    })


@login_required
def workload(request):
    """Carga de trabajo activa por persona, para detectar sobrecarga antes
    de asignar algo nuevo. Solo para superiores."""
    if not request.user.profile.can_manage_team:
        return HttpResponseForbidden("Solo disponible para superiores o administradores de equipo.")

    rows = []
    for member in request.user.profile.visible_users().select_related("profile", "profile__team"):
        active = Task.objects.filter(owner=member).exclude(
            status__in=[Task.Status.COMPLETADA, Task.Status.PROPUESTA])
        total = active.count()
        overdue = sum(1 for t in active if t.is_overdue)
        rows.append({
            "member": member,
            "alta": active.filter(priority=Task.Priority.ALTA).count(),
            "media": active.filter(priority=Task.Priority.MEDIA).count(),
            "baja": active.filter(priority=Task.Priority.BAJA).count(),
            "total": total,
            "overdue": overdue,
            "at_risk": total >= OVERLOAD_TOTAL_THRESHOLD or overdue >= OVERLOAD_OVERDUE_THRESHOLD,
        })
    rows.sort(key=lambda r: r["total"], reverse=True)
    max_total = max((r["total"] for r in rows), default=0)

    chart_data = mark_safe(json.dumps({
        "labels": [r["member"].get_full_name() or r["member"].username for r in rows],
        "alta": [r["alta"] for r in rows], "media": [r["media"] for r in rows],
        "baja": [r["baja"] for r in rows],
    }))
    return render(request, "dashboard/workload.html", {
        "rows": rows, "max_total": max_total, "chart_data": chart_data,
    })


def audit_log(request):
    """Trazabilidad: últimos cambios en tareas del equipo visible. Solo superiores."""
    if not request.user.profile.can_manage_team:
        return HttpResponseForbidden("Solo disponible para superiores o administradores de equipo.")
    visible_ids = request.user.profile.visible_users().values_list("pk", flat=True)
    entries = (TaskAuditLog.objects.filter(task__owner_id__in=visible_ids)
              .select_related("task", "actor", "task__owner")[:150])
    return render(request, "dashboard/audit_log.html", {"entries": entries})


TAG_HEX = {
    "slate": "#64748b", "red": "#ef4444", "amber": "#f59e0b", "emerald": "#10b981",
    "indigo": "#6366f1", "purple": "#a855f7", "pink": "#ec4899",
}


def _build_graph(user, scope):
    """Nodos = tareas (+ equipo/etiquetas como nodos "hub"), enlaces =
    dependencias y pertenencia a equipo/etiqueta. Datos para el mapa interactivo."""
    tasks_qs = Task.objects.filter(owner=user)
    if scope == "team":
        tasks_qs = Task.objects.filter(owner__in=user.profile.visible_users())
    tasks_qs = (tasks_qs.exclude(status=Task.Status.PROPUESTA)
                .select_related("team", "owner").prefetch_related("tags", "depends_on"))

    tasks = list(tasks_qs)
    task_ids = {t.pk for t in tasks}
    nodes, links = [], []
    seen_hubs = set()

    for t in tasks:
        nodes.append({
            "id": f"task-{t.pk}", "type": "task", "label": t.title,
            "status": t.status, "priority": t.priority, "url": f"/tareas/{t.pk}/",
            "owner": t.owner.get_full_name() or t.owner.username,
        })
        if t.team_id:
            key = f"team-{t.team_id}"
            if key not in seen_hubs:
                seen_hubs.add(key)
                nodes.append({"id": key, "type": "team", "label": t.team.name})
            links.append({"source": f"task-{t.pk}", "target": key, "kind": "team"})
        for tag in t.tags.all():
            key = f"tag-{tag.pk}"
            if key not in seen_hubs:
                seen_hubs.add(key)
                nodes.append({"id": key, "type": "tag", "label": tag.name,
                              "color": TAG_HEX.get(tag.color, "#64748b")})
            links.append({"source": f"task-{t.pk}", "target": key, "kind": "tag"})
        for dep in t.depends_on.all():
            if dep.pk in task_ids:
                links.append({"source": f"task-{dep.pk}", "target": f"task-{t.pk}", "kind": "depends"})

    return {"nodes": nodes, "links": links}


@login_required
def map_view(request):
    """Mapa interactivo tipo grafo: tareas propias como nodos, agrupadas por
    equipo/etiquetas y conectadas por dependencias."""
    graph_data = mark_safe(json.dumps(_build_graph(request.user, scope="mine")))
    return render(request, "dashboard/map.html", {"graph_data": graph_data})


@login_required
def map_data(request):
    scope = request.GET.get("scope", "mine")
    if scope not in ("mine", "team"):
        scope = "mine"
    return JsonResponse(_build_graph(request.user, scope))


def _report_rows(user, prev_week):
    today = timezone.localdate()
    week_start = today - timedelta(days=today.weekday())
    if prev_week:
        week_start -= timedelta(days=7)
    week_end = week_start + timedelta(days=7)

    rows = []
    for member in user.profile.visible_users().select_related("profile", "profile__team"):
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
    return rows, week_start, week_end


@login_required
def reports(request):
    """Productividad semanal del equipo; solo para superiores."""
    if not request.user.profile.can_manage_team:
        return HttpResponseForbidden("Solo disponible para superiores o administradores de equipo.")

    prev_week = request.GET.get("semana") == "anterior"
    today = timezone.localdate()
    rows, week_start, week_end = _report_rows(request.user, prev_week)

    # Tendencia de las últimas 8 semanas (independiente del toggle semana
    # actual/anterior, para tener siempre la misma referencia de contexto)
    visible = request.user.profile.visible_users()
    current_week_start = today - timedelta(days=today.weekday())
    trend_labels, trend_points, trend_completed = [], [], []
    for i in range(7, -1, -1):
        w_start = current_week_start - timedelta(weeks=i)
        w_end = w_start + timedelta(days=7)
        week_logs = TaskCompletionLog.objects.filter(
            user__in=visible, completed_at__date__gte=w_start, completed_at__date__lt=w_end
        ).select_related("task")
        trend_labels.append(w_start.strftime("%d/%m"))
        trend_points.append(sum(rewards_services._log_points(log) for log in week_logs))
        trend_completed.append(week_logs.count())

    chart_data = mark_safe(json.dumps({
        "trend_labels": trend_labels, "trend_points": trend_points,
        "trend_completed": trend_completed,
        "member_labels": [r["member"].get_full_name() or r["member"].username for r in rows],
        "member_points": [r["points"] for r in rows],
    }))

    return render(request, "dashboard/reports.html", {
        "rows": rows, "week_start": week_start,
        "week_end": week_end - timedelta(days=1), "prev_week": prev_week,
        "chart_data": chart_data,
    })


@login_required
def reports_export(request):
    """Descarga el reporte semanal como CSV (se abre directo en Excel)."""
    if not request.user.profile.can_manage_team:
        return HttpResponseForbidden("Solo disponible para superiores o administradores de equipo.")
    prev_week = request.GET.get("semana") == "anterior"
    rows, week_start, week_end = _report_rows(request.user, prev_week)

    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="reporte_{week_start}.csv"'
    response.write("﻿")  # BOM: para que Excel detecte UTF-8 y no rompa acentos
    writer = csv.writer(response)
    writer.writerow(["Colaborador", "Equipo", "Completadas", "Puntos", "% a tiempo",
                     "Vencidas ahora", "En progreso", "Racha"])
    for r in rows:
        writer.writerow([
            r["member"].get_full_name() or r["member"].username,
            r["member"].profile.team.name if r["member"].profile.team else "",
            r["completed"], r["points"],
            f'{r["on_time_pct"]}%' if r["on_time_pct"] is not None else "",
            r["overdue_now"], r["in_progress"], r["streak"],
        ])
    return response


def terms(request):
    return render(request, "marketing/terms.html")
