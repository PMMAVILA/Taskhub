from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render

from . import services
from .forms import FeedForm, NotionForm
from .models import CalendarFeed, NotionIntegration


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
