from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone

from accounts.models import Team


class TaskGroup(models.Model):
    """Agrupa copias de una misma tarea asignada a varias personas: cambiar
    el estado de una copia propaga el cambio a las demás."""
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "tarea conjunta"
        verbose_name_plural = "tareas conjuntas"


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
    group = models.ForeignKey(TaskGroup, on_delete=models.SET_NULL, null=True, blank=True,
                              related_name="tasks", verbose_name="tarea conjunta")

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
        self.sync_group_status()

    def can_edit(self, user):
        return user.pk in (self.owner_id, self.assigned_by_id)

    def group_mates(self):
        """Dueños de las demás copias de esta tarea conjunta."""
        if not self.group_id:
            return User.objects.none()
        return User.objects.filter(tasks__group_id=self.group_id).exclude(pk=self.owner_id).distinct()

    def sync_group_status(self):
        """Propaga el estado/fecha de completado de esta copia a sus hermanas
        de la misma tarea conjunta (tarea conjunta: si uno la completa,
        se marca completada para todos)."""
        if not self.group_id:
            return
        for sibling in Task.objects.filter(group_id=self.group_id).exclude(pk=self.pk):
            if sibling.status == self.status:
                continue
            sibling.status = self.status
            if self.status == self.Status.COMPLETADA:
                sibling.completed_at = self.completed_at or timezone.now()
                sibling.save(update_fields=["status", "completed_at"])
                TaskCompletionLog.objects.get_or_create(
                    task=sibling, user=sibling.owner,
                    defaults={"completed_at": sibling.completed_at})
            else:
                sibling.completed_at = None
                sibling.save(update_fields=["status", "completed_at"])


class TaskCompletionLog(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="completion_logs")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="completion_logs")
    completed_at = models.DateTimeField()

    class Meta:
        ordering = ["-completed_at"]
