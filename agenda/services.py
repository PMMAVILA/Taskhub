"""Lógica de agenda compartida entre 'Mi agenda' y la agenda de otra persona
(vistas día/semana/mes y cálculo de rangos libres/ocupados)."""
import calendar
from datetime import date, datetime, timedelta

from django.conf import settings
from django.utils import timezone
from django.utils.formats import date_format

from accounts.models import Absence
from tasks.models import Task
from .models import CalendarEvent

WORKDAY_START = getattr(settings, "WORKDAY_START_HOUR", 8)
WORKDAY_END = getattr(settings, "WORKDAY_END_HOUR", 19)
DEFAULT_EVENT_MINUTES = 60


def _day_bounds(day):
    start = timezone.make_aware(datetime.combine(day, datetime.min.time()))
    return start, start + timedelta(days=1)


def _free_ranges(day, events):
    """Huecos libres del día dentro del horario laboral, dado un queryset
    de eventos ya filtrado a ese día."""
    work_start = timezone.make_aware(datetime.combine(day, datetime.min.time())) \
        + timedelta(hours=WORKDAY_START)
    work_end = timezone.make_aware(datetime.combine(day, datetime.min.time())) \
        + timedelta(hours=WORKDAY_END)

    busy = []
    for e in events:
        start = max(e.start_at, work_start)
        end = e.end_at or (e.start_at + timedelta(minutes=DEFAULT_EVENT_MINUTES))
        end = min(end, work_end)
        if start < end:
            busy.append([start, end])
    busy.sort(key=lambda r: r[0])

    merged = []
    for start, end in busy:
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])

    free, cursor = [], work_start
    for start, end in merged:
        if cursor < start:
            free.append((cursor, start))
        cursor = max(cursor, end)
    if cursor < work_end:
        free.append((cursor, work_end))
    return free


def absence_for(user, day):
    return Absence.objects.filter(user=user, start_date__lte=day, end_date__gte=day).first()


def day_data(user, day):
    start, end = _day_bounds(day)
    absence = absence_for(user, day)
    events = list(CalendarEvent.objects.filter(owner=user, start_at__gte=start, start_at__lt=end)
                  .order_by("start_at"))
    due_tasks = (Task.objects.filter(owner=user, due_date__gte=start, due_date__lt=end)
                 .exclude(status__in=[Task.Status.COMPLETADA, Task.Status.PROPUESTA]))
    return {"date": day, "events": events, "due_tasks": due_tasks, "absence": absence,
           "free_ranges": [] if absence else _free_ranges(day, events)}


def common_free_ranges(users, day):
    """Intersección de los rangos libres de varias personas para un día:
    los huecos donde TODAS están disponibles a la vez. Si alguien está
    ausente ese día, no hay huecos comunes posibles."""
    users = list(users)
    if not users:
        return []
    if any(absence_for(u, day) for u in users):
        return []
    common = _free_ranges(day, CalendarEvent.objects.filter(owner=users[0]).filter(
        start_at__gte=_day_bounds(day)[0], start_at__lt=_day_bounds(day)[1]))
    for user in users[1:]:
        start, end = _day_bounds(day)
        ranges = _free_ranges(day, CalendarEvent.objects.filter(
            owner=user, start_at__gte=start, start_at__lt=end))
        merged = []
        for a_start, a_end in common:
            for b_start, b_end in ranges:
                overlap_start, overlap_end = max(a_start, b_start), min(a_end, b_end)
                if overlap_start < overlap_end:
                    merged.append((overlap_start, overlap_end))
        common = merged
    return common


def shift_month(base, months):
    month_index = base.year * 12 + (base.month - 1) + months
    return date(month_index // 12, month_index % 12 + 1, 1)


def build_agenda_context(user, vista, offset):
    """Contexto reutilizable por 'Mi agenda' y por la agenda de otra persona."""
    today = timezone.localdate()
    if vista not in ("dia", "semana", "mes"):
        vista = "semana"
    context = {"today": today, "vista": vista, "offset": offset}

    if vista == "dia":
        day = today + timedelta(days=offset)
        context["days"] = [day_data(user, day)]
        context["period_label"] = date_format(day, "l d/m/Y")
    elif vista == "mes":
        first = shift_month(today.replace(day=1), offset)
        _, num_days = calendar.monthrange(first.year, first.month)
        weeks, week = [], []
        for _ in range(first.weekday()):
            week.append(None)
        for day_number in range(1, num_days + 1):
            day = first.replace(day=day_number)
            data = day_data(user, day)
            data["total"] = len(data["events"]) + len(data["due_tasks"])
            week.append(data)
            if len(week) == 7:
                weeks.append(week)
                week = []
        if week:
            weeks.append(week + [None] * (7 - len(week)))
        context["weeks"] = weeks
        context["period_label"] = date_format(first, "F Y").capitalize()
    else:  # semana
        week_start = today - timedelta(days=today.weekday()) + timedelta(weeks=offset)
        context["days"] = [day_data(user, week_start + timedelta(days=i)) for i in range(7)]
        context["period_label"] = (f"Semana del {week_start.strftime('%d/%m')} al "
                                   f"{(week_start + timedelta(days=6)).strftime('%d/%m')}")
    return context
