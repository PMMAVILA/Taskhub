from datetime import timedelta

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone

from agenda.models import CalendarEvent
from tasks.models import Task
from .models import Notification, push


def _refresh_time_alerts(user):
    """Convierte en notificaciones los vencimientos/eventos dentro de la ventana."""
    now = timezone.now()
    window = timedelta(minutes=getattr(settings, "REMINDER_WINDOW_MINUTES", 60))
    open_tasks = (Task.objects.filter(owner=user, due_date__isnull=False)
                  .exclude(status__in=[Task.Status.COMPLETADA, Task.Status.PROPUESTA]))
    for t in open_tasks.filter(due_date__gte=now, due_date__lte=now + window):
        push(user, Notification.Kind.POR_VENCER,
             f"Por vencer: {t.title} — {timezone.localtime(t.due_date).strftime('%H:%M')}",
             ref_id=t.pk, url="/tareas/")
    for t in open_tasks.filter(due_date__lt=now):
        push(user, Notification.Kind.VENCIDA,
             f"Vencida: {t.title} — {timezone.localtime(t.due_date).strftime('%d/%m %H:%M')}",
             ref_id=t.pk, url="/tareas/")
    upcoming = CalendarEvent.objects.filter(owner=user, start_at__gte=now,
                                            start_at__lte=now + window)
    for e in upcoming:
        push(user, Notification.Kind.EVENTO,
             f"Evento próximo: {e.title} a las {timezone.localtime(e.start_at).strftime('%H:%M')}",
             ref_id=e.pk, url="/agenda/")


@login_required
def poll(request):
    """Consultado por el front cada minuto: devuelve pop-ups nuevos y el
    contador de la campana."""
    _refresh_time_alerts(request.user)
    pending = list(request.user.notifications.filter(popped=False)[:10])
    Notification.objects.filter(pk__in=[n.pk for n in pending]).update(popped=True)
    return JsonResponse({
        "popups": [{"id": n.pk, "kind": n.kind, "text": n.text, "url": n.url}
                   for n in pending],
        "unread": request.user.notifications.filter(read=False).count(),
        "proposals": Task.objects.filter(owner=request.user,
                                         status=Task.Status.PROPUESTA).count(),
    })


@login_required
def center(request):
    """Campana: historial de notificaciones. Visitarla las marca como leídas."""
    notifications = list(request.user.notifications.all()[:100])
    request.user.notifications.filter(read=False).update(read=True, popped=True)
    return render(request, "notifications/center.html", {"items": notifications})
