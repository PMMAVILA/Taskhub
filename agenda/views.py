import calendar
from datetime import date, timedelta

from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.formats import date_format

from tasks.models import Task
from .forms import EventForm
from .models import CalendarEvent


def _day_bounds(day):
    start = timezone.make_aware(timezone.datetime.combine(day, timezone.datetime.min.time()))
    return start, start + timedelta(days=1)


def _day_data(user, day):
    start, end = _day_bounds(day)
    events = CalendarEvent.objects.filter(owner=user, start_at__gte=start, start_at__lt=end)
    due_tasks = (Task.objects.filter(owner=user, due_date__gte=start, due_date__lt=end)
                 .exclude(status__in=[Task.Status.COMPLETADA, Task.Status.PROPUESTA]))
    return {"date": day, "events": events, "due_tasks": due_tasks}


def _shift_month(base, months):
    month_index = base.year * 12 + (base.month - 1) + months
    return date(month_index // 12, month_index % 12 + 1, 1)


@login_required
def agenda(request):
    today = timezone.localdate()
    vista = request.GET.get("vista", "semana")
    if vista not in ("dia", "semana", "mes"):
        vista = "semana"
    try:
        offset = int(request.GET.get("offset", 0))
    except ValueError:
        offset = 0

    if request.method == "POST":
        form = EventForm(request.POST)
        if form.is_valid():
            event = form.save(commit=False)
            event.owner = request.user
            event.save()
            return redirect(f"{request.path}?vista={vista}&offset={offset}")
    else:
        form = EventForm()

    context = {"form": form, "today": today, "vista": vista, "offset": offset}

    if vista == "dia":
        day = today + timedelta(days=offset)
        context["days"] = [_day_data(request.user, day)]
        context["period_label"] = date_format(day, "l d/m/Y")
    elif vista == "mes":
        first = _shift_month(today.replace(day=1), offset)
        _, num_days = calendar.monthrange(first.year, first.month)
        weeks, week = [], []
        for _ in range(first.weekday()):  # relleno hasta el lunes previo
            week.append(None)
        for day_number in range(1, num_days + 1):
            day = first.replace(day=day_number)
            data = _day_data(request.user, day)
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
        context["days"] = [_day_data(request.user, week_start + timedelta(days=i))
                           for i in range(7)]
        context["period_label"] = (f"Semana del {week_start.strftime('%d/%m')} al "
                                   f"{(week_start + timedelta(days=6)).strftime('%d/%m')}")

    return render(request, "agenda/agenda.html", context)
