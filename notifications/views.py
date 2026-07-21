import json
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import render
from django.utils import timezone

from agenda.models import CalendarEvent
from tasks.models import Task
from .models import Notification, PushSubscription, push
from .reminders import MAX_REMINDER_MINUTES
from .webpush import web_push_enabled

SERVICE_WORKER_JS = """
self.addEventListener('install', function() { self.skipWaiting(); });
self.addEventListener('activate', function(event) { event.waitUntil(clients.claim()); });
// Passthrough: no cachea nada todavia, pero su presencia con un handler de
// fetch es lo que Chrome/Edge exigen para poder instalar la app (PWA).
self.addEventListener('fetch', function(event) { return; });
self.addEventListener('push', function(event) {
  let data = {};
  try { data = event.data ? event.data.json() : {}; } catch (e) {}
  event.waitUntil(self.registration.showNotification(data.title || 'MDY TaskHub', {
    body: data.body || '',
    icon: '/static/favicon.svg',
    data: {url: data.url || '/'},
  }));
});
self.addEventListener('notificationclick', function(event) {
  event.notification.close();
  const url = (event.notification.data && event.notification.data.url) || '/';
  event.waitUntil(clients.openWindow(url));
});
"""


def service_worker(request):
    """Se sirve en /sw.js (no bajo /static/) para que su alcance cubra todo el sitio."""
    return HttpResponse(SERVICE_WORKER_JS, content_type="application/javascript")


def _refresh_time_alerts(user):
    """Convierte en notificaciones los vencimientos/eventos dentro de su ventana de
    anticipación (la estándar del sitio, o la que cada tarea/evento haya elegido)."""
    now = timezone.now()
    default_lead = getattr(settings, "REMINDER_WINDOW_MINUTES", 60)
    max_lookahead = timedelta(minutes=max(default_lead, MAX_REMINDER_MINUTES) + 1)

    open_tasks = (Task.objects.filter(owner=user, due_date__isnull=False)
                  .exclude(status__in=[Task.Status.COMPLETADA, Task.Status.PROPUESTA]))
    for t in open_tasks.filter(due_date__gte=now, due_date__lte=now + max_lookahead):
        lead = t.reminder_minutes if t.reminder_minutes is not None else default_lead
        if t.due_date - timedelta(minutes=lead) <= now:
            push(user, Notification.Kind.POR_VENCER,
                 f"Por vencer: {t.title} — {timezone.localtime(t.due_date).strftime('%H:%M')}",
                 ref_id=t.pk, url="/tareas/")
    for t in open_tasks.filter(due_date__lt=now):
        push(user, Notification.Kind.VENCIDA,
             f"Vencida: {t.title} — {timezone.localtime(t.due_date).strftime('%d/%m %H:%M')}",
             ref_id=t.pk, url="/tareas/")

    upcoming = CalendarEvent.objects.filter(owner=user, start_at__gte=now,
                                            start_at__lte=now + max_lookahead)
    for e in upcoming:
        lead = e.reminder_minutes if e.reminder_minutes is not None else default_lead
        if e.start_at - timedelta(minutes=lead) <= now:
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
    return render(request, "notifications/center.html", {
        "items": notifications,
        "web_push_enabled": web_push_enabled(),
        "vapid_public_key": settings.VAPID_PUBLIC_KEY,
        "is_subscribed": request.user.push_subscriptions.exists(),
    })


@login_required
def push_subscribe(request):
    if request.method != "POST":
        return HttpResponseBadRequest()
    try:
        data = json.loads(request.body)
        keys = data["keys"]
        PushSubscription.objects.update_or_create(
            endpoint=data["endpoint"],
            defaults={"user": request.user, "p256dh": keys["p256dh"], "auth": keys["auth"]})
    except (KeyError, ValueError, TypeError):
        return HttpResponseBadRequest()
    return JsonResponse({"ok": True})


@login_required
def push_unsubscribe(request):
    if request.method != "POST":
        return HttpResponseBadRequest()
    try:
        endpoint = json.loads(request.body).get("endpoint")
    except ValueError:
        endpoint = None
    if endpoint:
        request.user.push_subscriptions.filter(endpoint=endpoint).delete()
    return JsonResponse({"ok": True})
