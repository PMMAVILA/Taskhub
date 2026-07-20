from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render

from .forms import EventForm
from .models import CalendarEvent
from .services import build_agenda_context


def _int_or_zero(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


@login_required
def agenda(request):
    vista = request.GET.get("vista", "semana")
    offset = _int_or_zero(request.GET.get("offset", 0))

    if request.method == "POST":
        form = EventForm(request.POST)
        if form.is_valid():
            event = form.save(commit=False)
            event.owner = request.user
            event.save()
            return redirect(f"{request.path}?vista={vista}&offset={offset}")
    else:
        form = EventForm()

    context = build_agenda_context(request.user, vista, offset)
    context["form"] = form
    context["can_manage"] = True
    return render(request, "agenda/agenda.html", context)


@login_required
def event_detail(request, pk):
    """Detalle de una franja ocupada: horario, ubicación/sala, descripción,
    origen. Solo visible si el dueño del evento es un perfil que puedes ver."""
    event = get_object_or_404(CalendarEvent.objects.select_related("owner", "meeting"), pk=pk)
    if event.owner != request.user and event.owner not in request.user.profile.visible_users():
        return HttpResponseForbidden()
    return render(request, "agenda/partials/event_detail.html", {"event": event})
