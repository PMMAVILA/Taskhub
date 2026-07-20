from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from django.core import signing
from django.shortcuts import redirect as _redirect
from django.urls import reverse

from tasks import emails
from tasks.automations import run_automations
from tasks.models import Task
from . import services
from .forms import FeedForm, NotionForm, WebhookForm
from .models import CalendarFeed, GoogleAccount, NotionIntegration, WebhookConfig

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
    google_synced = (sum(1 for g in GoogleAccount.objects.filter(stale)
                         if services.sync_google_account(g) or True)
                     if services.google_enabled() else 0)

    overdue = (Task.objects.filter(due_date__lt=timezone.now(), overdue_notified=False)
               .exclude(status__in=[Task.Status.COMPLETADA, Task.Status.PROPUESTA])
               .select_related("owner"))
    notified = 0
    for task in overdue:
        emails.notify_overdue(task)
        task.overdue_notified = True
        task.save(update_fields=["overdue_notified"])
        notified += 1

    automations = run_automations()

    return JsonResponse({"ok": True, "feeds_synced": feeds_synced,
                         "notion_synced": notions_synced, "google_synced": google_synced,
                         "overdue_notified": notified, **automations})


@login_required
def index(request):
    notion = NotionIntegration.objects.filter(owner=request.user).first()
    webhook = WebhookConfig.objects.filter(owner=request.user).first()
    return render(request, "integrations/index.html", {
        "feeds": request.user.calendar_feeds.all(),
        "feed_form": FeedForm(),
        "notion": notion,
        "notion_form": NotionForm(instance=notion),
        "webhook": webhook,
        "webhook_form": WebhookForm(instance=webhook),
        "google_enabled": services.google_enabled(),
        "google_account": GoogleAccount.objects.filter(owner=request.user).first(),
        "google_redirect_uri": request.build_absolute_uri(reverse("integrations:google_callback")),
    })


def _google_redirect_uri(request):
    return request.build_absolute_uri(reverse("integrations:google_callback"))


@login_required
def google_connect(request):
    if not services.google_enabled():
        messages.error(request, "Google OAuth no está configurado en el servidor "
                                "(faltan GOOGLE_OAUTH_CLIENT_ID/SECRET).")
        return redirect("integrations:index")
    state = signing.dumps({"uid": request.user.pk})
    return _redirect(services.google_auth_url(_google_redirect_uri(request), state))


@login_required
def google_callback(request):
    error = request.GET.get("error")
    if error:
        messages.error(request, f"Google canceló la conexión: {error}")
        return redirect("integrations:index")
    try:
        state = signing.loads(request.GET.get("state", ""), max_age=600)
        assert state.get("uid") == request.user.pk
    except Exception:
        messages.error(request, "Sesión de conexión inválida o expirada; intenta de nuevo.")
        return redirect("integrations:index")
    try:
        tokens = services.google_exchange_code(request.GET.get("code", ""),
                                               _google_redirect_uri(request))
    except Exception as exc:
        messages.error(request, f"No se pudo completar la conexión con Google: {str(exc)[:120]}")
        return redirect("integrations:index")

    # Google solo envía refresh_token la primera vez que se autoriza; si el
    # usuario reconecta, hay que conservar el que ya teníamos guardado.
    existing = GoogleAccount.objects.filter(owner=request.user).first()
    refresh_token = tokens.get("refresh_token") or (existing.refresh_token if existing else "")
    if not refresh_token:
        messages.error(request, "Google no devolvió permiso persistente. Ve a "
                                "myaccount.google.com/permissions, quita el acceso de "
                                "MDY TaskHub y vuelve a conectarlo.")
        return redirect("integrations:index")

    account, _ = GoogleAccount.objects.update_or_create(
        owner=request.user,
        defaults={
            "refresh_token": refresh_token,
            "access_token": tokens.get("access_token", ""),
            "token_expiry": timezone.now() + timedelta(
                seconds=tokens.get("expires_in", 3600) - 60),
        })
    try:
        account.account_email = services.google_fetch_email(account.access_token)
        account.save(update_fields=["account_email"])
    except Exception:
        pass
    created = services.sync_google_account(account)
    if account.last_error:
        messages.warning(request, f"Cuenta conectada pero la sincronización falló: {account.last_error}")
    else:
        messages.success(request, f"Google Calendar conectado: {created} eventos importados.")
    return redirect("integrations:index")


@login_required
def google_sync(request):
    account = get_object_or_404(GoogleAccount, owner=request.user)
    if request.method == "POST":
        created = services.sync_google_account(account)
        if account.last_error:
            messages.warning(request, f"Error al sincronizar: {account.last_error}")
        else:
            messages.success(request, f"Google Calendar: {created} eventos importados.")
    return redirect("integrations:index")


@login_required
def google_disconnect(request):
    account = get_object_or_404(GoogleAccount, owner=request.user)
    if request.method == "POST":
        from agenda.models import CalendarEvent
        CalendarEvent.objects.filter(owner=request.user, source=CalendarEvent.Source.GOOGLE,
                                     feed__isnull=True).delete()
        account.delete()
        messages.success(request, "Google Calendar desconectado.")
    return redirect("integrations:index")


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


@login_required
def save_webhook(request):
    if request.method == "POST":
        instance = WebhookConfig.objects.filter(owner=request.user).first()
        form = WebhookForm(request.POST, instance=instance)
        if form.is_valid():
            webhook = form.save(commit=False)
            webhook.owner = request.user
            webhook.last_error = ""
            webhook.save()
            services.send_webhook(webhook, "✅ MDY TaskHub conectado. Aquí llegarán las "
                                           "alertas críticas del equipo.")
            if webhook.last_error:
                messages.warning(request, f"Webhook guardado pero la prueba falló: {webhook.last_error}")
            else:
                messages.success(request, "Webhook conectado — revisa el canal, debe haber llegado un mensaje de prueba.")
    return redirect("integrations:index")


@login_required
def delete_webhook(request):
    webhook = get_object_or_404(WebhookConfig, owner=request.user)
    if request.method == "POST":
        webhook.delete()
        messages.success(request, "Webhook desconectado.")
    return redirect("integrations:index")
