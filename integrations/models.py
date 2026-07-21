from django.contrib.auth.models import User
from django.db import models


class CalendarFeed(models.Model):
    """Calendario externo vía URL ICS privada (Google, Outlook/Teams, etc.)."""

    class Kind(models.TextChoices):
        GOOGLE = "google", "Google Calendar"
        TEAMS = "teams", "Outlook / Teams"
        OTRO = "otro", "Otro (ICS)"

    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="calendar_feeds")
    name = models.CharField("nombre", max_length=100)
    kind = models.CharField("tipo", max_length=10, choices=Kind.choices,
                            default=Kind.GOOGLE)
    ics_url = models.URLField("URL ICS privada", max_length=500)
    last_synced = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=300, blank=True, default="")

    class Meta:
        verbose_name = "calendario externo"
        verbose_name_plural = "calendarios externos"

    def __str__(self):
        return f"{self.name} ({self.get_kind_display()})"


class GoogleAccount(models.Model):
    """Conexión OAuth con Google Calendar (API oficial, funciona en Workspace
    aunque el admin tenga bloqueada la dirección ICS secreta)."""

    owner = models.OneToOneField(User, on_delete=models.CASCADE, related_name="google_account")
    refresh_token = models.CharField(max_length=300)
    access_token = models.CharField(max_length=300, blank=True, default="")
    token_expiry = models.DateTimeField(null=True, blank=True)
    account_email = models.CharField(max_length=200, blank=True, default="")
    last_synced = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=300, blank=True, default="")

    class Meta:
        verbose_name = "cuenta Google"
        verbose_name_plural = "cuentas Google"

    def __str__(self):
        return f"Google de {self.owner.get_username()}"


class WebhookConfig(models.Model):
    """Webhook entrante de Slack o Teams para recibir alertas críticas del
    equipo (tareas vencidas, escaladas, propuestas rechazadas)."""

    class Kind(models.TextChoices):
        SLACK = "slack", "Slack"
        TEAMS = "teams", "Microsoft Teams"

    owner = models.OneToOneField(User, on_delete=models.CASCADE, related_name="webhook")
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.SLACK)
    url = models.URLField("URL del webhook", max_length=500)
    last_error = models.CharField(max_length=300, blank=True, default="")
    notify_kinds = models.CharField(
        "tipos que disparan el webhook", max_length=200, blank=True, default="",
        help_text="Vacío = solo las alertas críticas (vencidas, escaladas, propuestas "
                  "rechazadas, sobrecarga).")

    class Meta:
        verbose_name = "webhook"

    def __str__(self):
        return f"{self.get_kind_display()} de {self.owner.get_username()}"


class NotionIntegration(models.Model):
    """Conexión a una base de datos de Notion por token de integración interna."""

    owner = models.OneToOneField(User, on_delete=models.CASCADE, related_name="notion")
    token = models.CharField("token de integración", max_length=200)
    database_id = models.CharField("ID de la base de datos", max_length=100)
    last_synced = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=300, blank=True, default="")

    class Meta:
        verbose_name = "integración Notion"

    def __str__(self):
        return f"Notion de {self.owner.get_username()}"
