from django.contrib.auth.models import User
from django.db import models

from tasks.models import Task


class CalendarEvent(models.Model):
    class Source(models.TextChoices):
        MANUAL = "manual", "Manual"
        GOOGLE = "google", "Google Calendar"
        TEAMS = "teams", "Microsoft Teams"
        NOTION = "notion", "Notion"

    title = models.CharField("título", max_length=200)
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="events",
                              verbose_name="dueño")
    start_at = models.DateTimeField("inicio")
    end_at = models.DateTimeField("fin", null=True, blank=True)
    location = models.CharField("ubicación / sala", max_length=300, blank=True, default="")
    description = models.TextField("descripción", blank=True, default="")
    attendees_text = models.CharField("invitados", max_length=500, blank=True, default="")
    related_task = models.ForeignKey(Task, on_delete=models.SET_NULL, null=True, blank=True,
                                     related_name="events", verbose_name="tarea relacionada")
    source = models.CharField("origen", max_length=10, choices=Source.choices,
                              default=Source.MANUAL)
    feed = models.ForeignKey("integrations.CalendarFeed", on_delete=models.CASCADE,
                             null=True, blank=True, related_name="events")
    meeting = models.ForeignKey("meetings.Meeting", on_delete=models.CASCADE,
                                null=True, blank=True, related_name="events")
    external_uid = models.CharField(max_length=255, blank=True, default="")
    reminder_minutes = models.IntegerField(
        "recordarme", null=True, blank=True,
        help_text="Minutos de anticipación antes del inicio. Vacío = recordatorio estándar.")

    class Meta:
        ordering = ["start_at"]
        verbose_name = "evento"

    def __str__(self):
        return self.title
