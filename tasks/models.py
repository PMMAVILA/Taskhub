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


class Tag(models.Model):
    COLOR_CHOICES = [
        ("slate", "Gris"), ("red", "Rojo"), ("amber", "Ámbar"), ("emerald", "Verde"),
        ("indigo", "Índigo"), ("purple", "Morado"), ("pink", "Rosa"),
    ]
    name = models.CharField(max_length=40, unique=True)
    color = models.CharField(max_length=10, choices=COLOR_CHOICES, default="slate")

    class Meta:
        ordering = ["name"]
        verbose_name = "etiqueta"

    def __str__(self):
        return self.name

    def badge_classes(self):
        return {
            "slate": "bg-slate-100 text-slate-600", "red": "bg-red-100 text-red-700",
            "amber": "bg-amber-100 text-amber-700", "emerald": "bg-emerald-100 text-emerald-700",
            "indigo": "bg-indigo-100 text-indigo-700", "purple": "bg-purple-100 text-purple-700",
            "pink": "bg-pink-100 text-pink-700",
        }[self.color]


class TaskGroup(models.Model):
    """Agrupa copias de una misma tarea asignada a varias personas: cambiar
    el estado de una copia propaga el cambio a las demás."""
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "tarea conjunta"
        verbose_name_plural = "tareas conjuntas"


class TaskQuerySet(models.QuerySet):
    def alive(self):
        return self.filter(deleted_at__isnull=True)


class TaskManager(models.Manager):
    """Manager por defecto: excluye las tareas en la papelera para no tener
    que tocar cada consulta existente en el resto de la app."""
    def get_queryset(self):
        return TaskQuerySet(self.model, using=self._db).filter(deleted_at__isnull=True)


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
    start_date = models.DateField("fecha de inicio", null=True, blank=True)
    depends_on = models.ManyToManyField("self", symmetrical=False, blank=True,
                                        related_name="blocks", verbose_name="depende de")
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    overdue_notified = models.BooleanField(default=False)
    escalated_notified = models.BooleanField(default=False)
    group = models.ForeignKey(TaskGroup, on_delete=models.SET_NULL, null=True, blank=True,
                              related_name="tasks", verbose_name="tarea conjunta")
    recurrence = models.CharField("se repite", max_length=10, choices=RECURRENCE_CHOICES,
                                  blank=True, default="")
    deleted_at = models.DateTimeField(null=True, blank=True)
    tags = models.ManyToManyField(Tag, blank=True, related_name="tasks")
    reminder_minutes = models.IntegerField(
        "recordarme", null=True, blank=True,
        help_text="Minutos de anticipación antes de la fecha límite. Vacío = recordatorio estándar.")

    objects = TaskManager()
    all_objects = models.Manager()  # incluye las eliminadas (papelera / restaurar)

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

    def soft_delete(self):
        self.deleted_at = timezone.now()
        self.save(update_fields=["deleted_at"])

    def restore(self):
        self.deleted_at = None
        self.save(update_fields=["deleted_at"])

    def subitem_progress(self):
        total = self.subitems.count()
        if not total:
            return None
        done = self.subitems.filter(done=True).count()
        return {"done": done, "total": total, "pct": round(100 * done / total)}

    def total_time_seconds(self):
        return sum(e.seconds for e in self.time_entries.all())

    def running_time_entry(self, user):
        return self.time_entries.filter(user=user, ended_at__isnull=True).first()

    def unmet_dependencies(self):
        return self.depends_on.exclude(status=Task.Status.COMPLETADA)

    def group_mates(self):
        """Dueños de las demás copias de esta tarea conjunta."""
        if not self.group_id:
            return User.objects.none()
        return (User.objects.filter(tasks__group_id=self.group_id, tasks__deleted_at__isnull=True)
                .exclude(pk=self.owner_id).distinct())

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


class TaskSubitem(models.Model):
    """Un punto del checklist de una tarea (subtarea ligera)."""
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="subitems")
    text = models.CharField(max_length=300)
    done = models.BooleanField(default=False)
    order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["order", "created_at"]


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


class TaskTemplate(models.Model):
    """Plantilla reutilizable: título + prioridad + checklist predefinido,
    para no recrear el mismo set de tareas cada vez (ej. "Cierre de mes")."""
    name = models.CharField("nombre", max_length=100)
    description = models.TextField("descripción", blank=True, default="")
    priority = models.CharField("prioridad", max_length=10, choices=Task.Priority.choices,
                                default=Task.Priority.MEDIA)
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name="task_templates")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "plantilla de tarea"

    def __str__(self):
        return self.name

    def apply(self, owner, assigned_by, due_date=None):
        """Crea una tarea real (con su checklist) a partir de esta plantilla."""
        task = Task.objects.create(
            title=self.name, description=self.description, priority=self.priority,
            owner=owner, assigned_by=assigned_by,
            team=getattr(owner.profile, "team", None), due_date=due_date)
        for i, item in enumerate(self.items.all()):
            TaskSubitem.objects.create(task=task, text=item.text, order=i)
        return task


class TaskTemplateItem(models.Model):
    template = models.ForeignKey(TaskTemplate, on_delete=models.CASCADE, related_name="items")
    text = models.CharField(max_length=300)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order"]


class TaskCompletionLog(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="completion_logs")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="completion_logs")
    completed_at = models.DateTimeField()

    class Meta:
        ordering = ["-completed_at"]


class TaskAuditLog(models.Model):
    """Trazabilidad: quién cambió qué y cuándo en una tarea."""
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="audit_logs")
    actor = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                              related_name="task_audit_entries")
    action = models.CharField(max_length=300)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


def log_task_action(task, actor, action):
    TaskAuditLog.objects.create(task=task, actor=actor, action=action[:300])


class TaskTimeEntry(models.Model):
    """Cronómetro: un tramo de tiempo trabajado en una tarea. `ended_at` nulo
    significa que el cronómetro sigue corriendo."""
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="time_entries")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="time_entries")
    started_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-started_at"]

    @property
    def seconds(self):
        end = self.ended_at or timezone.now()
        return max(0, int((end - self.started_at).total_seconds()))
