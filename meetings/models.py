from django.contrib.auth.models import User
from django.db import models


class Meeting(models.Model):
    """Reunión agendada desde la app. Genera un CalendarEvent por cada
    asistente interno (incluido el organizador) y se replica hacia fuera
    según cada caso: Google Calendar (API), invitación .ics por correo
    (Teams/Outlook y externos) y una página en Notion si corresponde."""

    organizer = models.ForeignKey(User, on_delete=models.CASCADE, related_name="organized_meetings")
    title = models.CharField("título", max_length=200)
    description = models.TextField("descripción", blank=True, default="")
    location = models.CharField("ubicación / sala / enlace", max_length=300, blank=True, default="")
    video_call = models.BooleanField("generar videollamada de Google Meet", default=False)
    start_at = models.DateTimeField("inicio")
    end_at = models.DateTimeField("fin")
    attendees = models.ManyToManyField(User, related_name="meetings", blank=True,
                                       verbose_name="asistentes internos")
    external_emails = models.CharField("invitados externos", max_length=500, blank=True, default="",
                                       help_text="correos separados por coma")
    created_at = models.DateTimeField(auto_now_add=True)

    # Estado de la sincronización externa, para mostrar feedback al organizador
    google_synced = models.BooleanField(default=False)
    google_error = models.CharField(max_length=300, blank=True, default="")
    notion_synced_for = models.CharField(max_length=300, blank=True, default="")
    ics_emails_sent = models.CharField(max_length=500, blank=True, default="")

    class Meta:
        ordering = ["-start_at"]
        verbose_name = "reunión"

    def __str__(self):
        return self.title

    def external_email_list(self):
        return [e.strip() for e in self.external_emails.split(",") if e.strip()]


class MeetingAttachment(models.Model):
    meeting = models.ForeignKey(Meeting, on_delete=models.CASCADE, related_name="attachments")
    file = models.FileField("archivo", upload_to="meeting_attachments/%Y/%m/")
    uploaded_by = models.ForeignKey(User, on_delete=models.CASCADE)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at"]

    def filename(self):
        return self.file.name.rsplit("/", 1)[-1]
