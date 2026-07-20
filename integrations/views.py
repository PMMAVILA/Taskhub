from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from tasks import emails
from tasks.models import Task
from . import services
from .forms import FeedForm, NotionForm
from .models import CalendarFeed, NotionIntegration

SYNC_EVERY = timedelta(hours=1)


def tick(request):
    """Endpoint público para el monitor externo (UptimeRobot cada 5 min).

    Aprovecha cada visita para (a) sincronizar los calendarios que llevan más
    de una hora sin actualizarse y (b) enviar correos de tareas recién vencidas.
    El filtro por antigüedad hace que sea inocuo aunque lo visiten seguido.
    """
    cutoff = timezone.now() - SYNC_EVERY
    stale = Q(last_synced__isnull=True) | Q(last_synced__lt=cutoff)

    feeds_synced = sum(1 for f in CalendarFeed.objects.filter(stale)
                       if services.sync_feed(f) or True)
    notions_synced = sum(1 for n in NotionIntegration.objects.filter(stale)
                         if services.sync_notion(n) or True)

    overdue = (Task.objects.filter(due_date__lt=timezone.now(), overdue_notified=False)
               .exclude(status__in=[Task.Status.COMPLETADA, Task.Status.PROPUESTA])
               .select_related("owner"))
    notified = 0
    for task in overdue:
        emails.notify_overdue(task)
        task.overdue_notified = True
        task.save(update_fields=["overdue_notified"])
        notified += 1

    return JsonResponse({"ok": True, "feeds_synced": feeds_synced,
                         "notion_synced": notions_synced, "overdue_notified": notified})


@login_required
def index(request):
    notion = NotionIntegration.objects.filter(owner=request.user).first()
    return render(request, "integrations/index.html", {
        "feeds": request.user.calendar_feeds.all(),
        "feed_form": FeedForm(),
        "notion": notion,
        "notion_form": NotionForm(instance=notion),
    })


@login_required
def add_feed(request):
    if request.method == "POST":
        form = FeedForm(request.POST)
        if form.is_valid():
            feed = form.save(commit=False)
            feed.owner = request.user
            feed.save()
            created = services.sync_feed(feed)
            if feed.last_error:
                messages.warning(request, f"Calendario agregado pero la sincronización falló: {feed.last_error}")
            else:
                messages.success(request, f"Calendario conectado: {created} eventos importados.")
        else:
            messages.error(request, "Revisa los datos del calendario.")
    return redirect("integrations:index")


@login_required
def sync_feed(request, pk):
    feed = get_object_or_404(CalendarFeed, pk=pk, owner=request.user)
    if request.method == "POST":
        created = services.sync_feed(feed)
        if feed.last_error:
            messages.warning(request, f"Error al sincronizar: {feed.last_error}")
        else:
            messages.success(request, f"{feed.name}: {created} eventos importados.")
    return redirect("integrations:index")


@login_required
def delete_feed(request, pk):
    feed = get_object_or_404(CalendarFeed, pk=pk, owner=request.user)
    if request.method == "POST":
        feed.delete()  # borra en cascada sus eventos importados
        messages.success(request, "Calendario desconectado.")
    return redirect("integrations:index")


@login_required
def save_notion(request):
    if request.method == "POST":
        instance = NotionIntegration.objects.filter(owner=request.user).first()
        form = NotionForm(request.POST, instance=instance)
        if form.is_valid():
            notion = form.save(commit=False)
            notion.owner = request.user
            notion.save()
            created = services.sync_notion(notion)
            if notion.last_error:
                messages.warning(request, f"Notion guardado pero la sincronización falló: {notion.last_error}")
            else:
                messages.success(request, f"Notion conectado: {created} elementos importados.")
    return redirect("integrations:index")


@login_required
def sync_notion(request):
    notion = get_object_or_404(NotionIntegration, owner=request.user)
    if request.method == "POST":
        created = services.sync_notion(notion)
        if notion.last_error:
            messages.warning(request, f"Error al sincronizar Notion: {notion.last_error}")
        else:
            messages.success(request, f"Notion: {created} elementos importados.")
    return redirect("integrations:index")


@login_required
def delete_notion(request):
    notion = get_object_or_404(NotionIntegration, owner=request.user)
    if request.method == "POST":
        from agenda.models import CalendarEvent
        CalendarEvent.objects.filter(owner=request.user,
                                     source=CalendarEvent.Source.NOTION).delete()
        notion.delete()
        messages.success(request, "Notion desconectado.")
    return redirect("integrations:index")
