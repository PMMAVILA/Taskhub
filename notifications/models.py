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


def push(user, kind, text, ref_id=None, url=""):
    """Crea una notificación. Con ref_id es idempotente (no duplica el aviso
    del mismo objeto y tipo, p. ej. la misma tarea vencida)."""
    if ref_id is not None:
        Notification.objects.get_or_create(
            user=user, kind=kind, ref_id=ref_id,
            defaults={"text": text, "url": url})
    else:
        Notification.objects.create(user=user, kind=kind, text=text, url=url)
