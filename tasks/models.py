from datetime import timedelta

from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone

from accounts.models import Team

RECURRENCE_CHOICES = [
    ("", "No se repite"),
    ("diaria", "Diaria"),
    ("semanal", "Semanal"),
    ("mensual", "Mensual"),
]


def _add_months(dt, months):
    month_index = dt.year * 12 + (dt.month - 1) + months
    year, month = month_index // 12, month_index % 12 + 1
    day = min(dt.day, [31, 29 if year % 4 == 0 and (year % 100 != 0 or year % 400 == 0) else 28,
                       31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1])
    return dt.replace(year=year, month=month, day=day)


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
    escalated_notified = models.BooleanField(default=False)
    group = models.ForeignKey(TaskGroup, on_delete=models.SET_NULL, null=True, blank=True,
                              related_name="tasks", verbose_name="tarea conjunta")
    recurrence = models.CharField("se repite", max_length=10, choices=RECURRENCE_CHOICES,
                                  blank=True, default="")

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
        self.spawn_next_occurrence()

    def spawn_next_occurrence(self):
        """Si la tarea se repite, crea la siguiente ocurrencia con la fecha
        límite corrida. Las tareas conjuntas solo generan la siguiente copia
        para el responsable principal (evita duplicar el grupo)."""
        if not self.recurrence or not self.due_date:
            return None
        if self.recurrence == "diaria":
            next_due = self.due_date + timedelta(days=1)
        elif self.recurrence == "semanal":
            next_due = self.due_date + timedelta(weeks=1)
        else:
            next_due = _add_months(self.due_date, 1)
        return Task.objects.create(
            title=self.title, description=self.description, owner=self.owner,
            assigned_by=self.assigned_by, team=self.team, priority=self.priority,
            due_date=next_due, recurrence=self.recurrence, status=Task.Status.PENDIENTE)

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


class TaskAttachment(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="attachments")
    file = models.FileField("archivo", upload_to="task_attachments/%Y/%m/")
    uploaded_by = models.ForeignKey(User, on_delete=models.CASCADE)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at"]

    def filename(self):
        return self.file.name.rsplit("/", 1)[-1]


class TaskComment(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name="task_comments")
    text = models.TextField("comentario", max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        verbose_name = "comentario"


class TaskCompletionLog(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="completion_logs")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="completion_logs")
    completed_at = models.DateTimeField()

    class Meta:
        ordering = ["-completed_at"]
