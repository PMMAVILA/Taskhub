from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils import timezone

from tasks.models import Task
from .forms import EventForm
from .models import CalendarEvent


@login_required
def agenda(request):
    today = timezone.localdate()
    days = []
    for offset in range(7):
        day = today + timedelta(days=offset)
        start = timezone.make_aware(timezone.datetime.combine(day, timezone.datetime.min.time()))
        end = start + timedelta(days=1)
        events = CalendarEvent.objects.filter(owner=request.user,
                                              start_at__gte=start, start_at__lt=end)
        due_tasks = (Task.objects.filter(owner=request.user,
                                         due_date__gte=start, due_date__lt=end)
                     .exclude(status=Task.Status.COMPLETADA))
        days.append({"date": day, "events": events, "due_tasks": due_tasks})

    if request.method == "POST":
        form = EventForm(request.POST)
        if form.is_valid():
            event = form.save(commit=False)
            event.owner = request.user
            event.save()
            return redirect("agenda:agenda")
    else:
        form = EventForm()

    return render(request, "agenda/agenda.html", {"days": days, "form": form, "today": today})
