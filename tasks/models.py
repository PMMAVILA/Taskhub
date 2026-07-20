from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone

from accounts.models import Team


class Task(models.Model):
    class Priority(models.TextChoices):
        ALTA = "alta", "Alta"
        MEDIA = "media", "Media"
        BAJA = "baja", "Baja"

    class Status(models.TextChoices):
        PROPUESTA = "propuesta", "Propuesta"  # esperando aprobación del responsable
        PENDIENTE = "pendiente", "Pendiente"
        EN_PROGRESO = "en_progreso", "En progreso"
        COMPLETADA = "completada", "Completada"

    title = models.CharField("título", max_length=200)
    description = models.TextField("descripción", blank=True)
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="tasks",
                              verbose_name="responsable")
    assigned_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="assigned_tasks", verbose_name="asignada por")
    team = models.ForeignKey(Team, on_delete=models.SET_NULL, null=True, blank=True,
                             verbose_name="equipo")
    priority = models.CharField("prioridad", max_length=10, choices=Priority.choices,
                                default=Priority.MEDIA)
    status = models.CharField("estado", max_length=15, choices=Status.choices,
                              default=Status.PENDIENTE)
    due_date = models.DateTimeField("fecha límite", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    overdue_notified = models.BooleanField(default=False)

    class Meta:
        ordering = ["due_date", "-priority"]
        verbose_name = "tarea"

    def __str__(self):
        return self.title

    @property
    def is_overdue(self):
        return (self.due_date and self.status != self.Status.COMPLETADA
                and self.due_date < timezone.now())

    def mark_completed(self):
        self.status = self.Status.COMPLETADA
        self.completed_at = timezone.now()
        self.save()
        TaskCompletionLog.objects.create(task=self, user=self.owner, completed_at=self.completed_at)

    def can_edit(self, user):
        return user.pk in (self.owner_id, self.assigned_by_id)


class TaskCompletionLog(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="completion_logs")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="completion_logs")
    completed_at = models.DateTimeField()

    class Meta:
        ordering = ["-completed_at"]
