from django.contrib.auth.models import User
from django.db import models


class Notification(models.Model):
    """Aviso para un usuario. `popped` controla el pop-up (se muestra una sola
    vez); `read` controla el contador de la campana."""

    class Kind(models.TextChoices):
        ASIGNADA = "asignada", "Tarea asignada"
        PROPUESTA = "propuesta", "Tarea propuesta"
        PROPUESTA_ACEPTADA = "prop_ok", "Propuesta aceptada"
        PROPUESTA_RECHAZADA = "prop_no", "Propuesta rechazada"
        POR_VENCER = "vence", "Tarea por vencer"
        VENCIDA = "vencida", "Tarea vencida"
        EVENTO = "evento", "Evento próximo"
        REUNION = "reunion", "Reunión agendada"
        MENCION = "mencion", "Mención en comentario"
        ESCALADA = "escalada", "Tarea escalada al superior"
        RACHA = "racha", "Racha en riesgo"
        SOBRECARGA = "sobrecarga", "Riesgo de sobrecarga"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="notifications")
    kind = models.CharField(max_length=12, choices=Kind.choices)
    text = models.CharField(max_length=300)
    url = models.CharField(max_length=200, blank=True, default="")
    ref_id = models.IntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    read = models.BooleanField(default=False)
    popped = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "notificación"
        verbose_name_plural = "notificaciones"

    def __str__(self):
        return f"[{self.get_kind_display()}] {self.text[:50]}"


class PushSubscription(models.Model):
    """Suscripción de notificaciones push del navegador (Web Push API):
    llega el aviso aunque la pestaña esté cerrada. Un usuario puede tener
    varias (un dispositivo/navegador cada una)."""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="push_subscriptions")
    endpoint = models.URLField(max_length=500, unique=True)
    p256dh = models.CharField(max_length=200)
    auth = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "suscripción push"
        verbose_name_plural = "suscripciones push"


CRITICAL_KINDS = {Notification.Kind.VENCIDA, Notification.Kind.ESCALADA,
                  Notification.Kind.PROPUESTA_RECHAZADA, Notification.Kind.SOBRECARGA}


def push(user, kind, text, ref_id=None, url=""):
    """Crea una notificación. Con ref_id es idempotente (no duplica el aviso
    del mismo objeto y tipo, p. ej. la misma tarea vencida). Según lo que
    cada quien haya configurado en su webhook, también se reenvía a
    Slack/Teams (por defecto, solo los tipos críticos)."""
    if ref_id is not None:
        notif, created = Notification.objects.get_or_create(
            user=user, kind=kind, ref_id=ref_id,
            defaults={"text": text, "url": url})
    else:
        notif = Notification.objects.create(user=user, kind=kind, text=text, url=url)
        created = True
    if created:
        _push_to_webhook(user, kind, text)
        from .webpush import send_web_push
        send_web_push(user, "MDY TaskHub", text, url)
    return notif


def _push_to_webhook(user, kind, text):
    from integrations.models import WebhookConfig
    from integrations import services as integ_services
    config = WebhookConfig.objects.filter(owner=user).first()
    if not config:
        return
    allowed = config.notify_kinds.split(",") if config.notify_kinds else \
        [k.value for k in CRITICAL_KINDS]
    if kind in allowed:
        integ_services.send_webhook(config, f"🔔 MDY TaskHub: {text}")
