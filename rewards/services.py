"""Cálculo de puntos, rachas y badges a partir de TaskCompletionLog.

Todo es derivado (no se persiste): con equipos pequeños el costo es
despreciable y evita inconsistencias al reabrir/eliminar tareas.
"""
from datetime import timedelta

from django.utils import timezone

from tasks.models import Task, TaskCompletionLog

POINTS_BY_PRIORITY = {
    Task.Priority.ALTA: 15,
    Task.Priority.MEDIA: 10,
    Task.Priority.BAJA: 5,
}
ON_TIME_BONUS = 5


def _log_points(log):
    base = POINTS_BY_PRIORITY.get(log.task.priority, 10)
    if log.task.due_date and log.completed_at <= log.task.due_date:
        base += ON_TIME_BONUS
    return base


def user_logs(user):
    return TaskCompletionLog.objects.filter(user=user).select_related("task")


def points_summary(user):
    today = timezone.localdate()
    week_start = today - timedelta(days=today.weekday())
    totals = {"today": 0, "week": 0, "total": 0}
    for log in user_logs(user):
        pts = _log_points(log)
        day = timezone.localtime(log.completed_at).date()
        totals["total"] += pts
        if day >= week_start:
            totals["week"] += pts
        if day == today:
            totals["today"] += pts
    return totals


def completion_dates(user):
    return {timezone.localtime(log.completed_at).date() for log in user_logs(user)}


def current_streak(user):
    """Días consecutivos (terminando hoy o ayer) con al menos una tarea completada."""
    dates = completion_dates(user)
    if not dates:
        return 0
    day = timezone.localdate()
    if day not in dates:
        day -= timedelta(days=1)  # la racha sigue viva si ayer sí completó
    streak = 0
    while day in dates:
        streak += 1
        day -= timedelta(days=1)
    return streak


BADGES = [
    ("🥇", "Primera tarea", "Completa tu primera tarea"),
    ("🔥", "Constante", "Racha de 3 días seguidos"),
    ("🏆", "Semana perfecta", "Racha de 7 días seguidos"),
    ("💪", "Productivo", "25 tareas completadas"),
    ("🤖", "Máquina", "100 tareas completadas"),
    ("🌅", "Madrugador", "Completa una tarea antes de las 9 am"),
    ("⚡", "Cazaprioridades", "10 tareas de prioridad alta"),
]


def badges_for(user):
    logs = list(user_logs(user))
    total = len(logs)
    streak = current_streak(user)
    high = sum(1 for l in logs if l.task.priority == Task.Priority.ALTA)
    early = any(timezone.localtime(l.completed_at).hour < 9 for l in logs)
    earned_flags = [total >= 1, streak >= 3, streak >= 7, total >= 25,
                    total >= 100, early, high >= 10]
    return [{"icon": i, "name": n, "desc": d, "earned": e}
            for (i, n, d), e in zip(BADGES, earned_flags)]


def activity_heatmap(user, weeks=18):
    """Cuadrícula estilo 'contribuciones' de GitHub: tareas completadas por
    día en las últimas `weeks` semanas, agrupadas lunes–domingo."""
    today = timezone.localdate()
    start = today - timedelta(days=weeks * 7 - 1)
    start -= timedelta(days=start.weekday())
    counts = {}
    for log in user_logs(user):
        d = timezone.localtime(log.completed_at).date()
        if d >= start:
            counts[d] = counts.get(d, 0) + 1
    grid, cursor = [], start
    for _ in range(weeks):
        week = [{"date": cursor + timedelta(days=i),
                 "count": counts.get(cursor + timedelta(days=i), 0),
                 "future": (cursor + timedelta(days=i)) > today} for i in range(7)]
        grid.append(week)
        cursor += timedelta(days=7)
    return grid


def monthly_leaderboard(users, month_start=None, month_end=None):
    """Ranking del mes (temporada mensual): por defecto, el mes en curso."""
    today = timezone.localdate()
    if month_start is None:
        month_start = today.replace(day=1)
    if month_end is None:
        month_end = today + timedelta(days=1)
    rows = []
    for u in users:
        points = count = 0
        for log in user_logs(u):
            d = timezone.localtime(log.completed_at).date()
            if month_start <= d < month_end:
                points += _log_points(log)
                count += 1
        rows.append({"user": u, "points": points, "count": count})
    rows.sort(key=lambda r: r["points"], reverse=True)
    return rows


def previous_month_mvp(users):
    """Quién ganó la temporada del mes pasado (para reconocerlo en el actual)."""
    today = timezone.localdate()
    this_month_start = today.replace(day=1)
    last_month_start = (this_month_start - timedelta(days=1)).replace(day=1)
    rows = monthly_leaderboard(users, last_month_start, this_month_start)
    return rows[0] if rows and rows[0]["points"] > 0 else None


def leaderboard(users):
    """Ranking semanal de puntos para los usuarios visibles."""
    week_start = timezone.localdate() - timedelta(days=timezone.localdate().weekday())
    rows = []
    for u in users:
        week_pts = 0
        count = 0
        for log in user_logs(u):
            if timezone.localtime(log.completed_at).date() >= week_start:
                week_pts += _log_points(log)
                count += 1
        rows.append({"user": u, "points": week_pts, "count": count,
                     "streak": current_streak(u)})
    rows.sort(key=lambda r: r["points"], reverse=True)
    return rows
