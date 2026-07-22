from django.contrib.auth.models import User
from django.db import models


class Team(models.Model):
    name = models.CharField("nombre", max_length=100, unique=True)

    class Meta:
        verbose_name = "equipo"

    def __str__(self):
        return self.name


class Profile(models.Model):
    class Role(models.TextChoices):
        COLABORADOR = "colaborador", "Colaborador"
        ADMIN_EQUIPO = "admin_equipo", "Admin de equipo"
        SUPERIOR = "superior", "Superior"

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    role = models.CharField("rol", max_length=20, choices=Role.choices, default=Role.COLABORADOR)
    team = models.ForeignKey(Team, on_delete=models.SET_NULL, null=True, blank=True,
                             related_name="members", verbose_name="equipo")
    manager = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="reports", verbose_name="superior directo")
    two_factor_secret = models.CharField(max_length=32, blank=True, default="")
    two_factor_enabled = models.BooleanField(default=False)

    class Meta:
        verbose_name = "perfil"
        verbose_name_plural = "perfiles"

    def __str__(self):
        return f"{self.user.get_username()} ({self.get_role_display()})"

    @property
    def is_superior(self):
        return self.role == self.Role.SUPERIOR

    @property
    def can_manage_team(self):
        """Ve reportes/carga de trabajo/auditoría y el pulso de su equipo (sin
        ser superior de toda la organización)."""
        return self.role in (self.Role.ADMIN_EQUIPO, self.Role.SUPERIOR)

    def visible_users(self):
        """Usuarios cuyas tareas/agenda puede ver este perfil (solo lectura)."""
        if self.is_superior:
            return User.objects.filter(is_active=True)
        if self.team_id:
            return User.objects.filter(is_active=True, profile__team_id=self.team_id)
        return User.objects.filter(pk=self.user_id)


class Absence(models.Model):
    """Ausencia/vacaciones: bloquea la agenda de la persona esos días y
    avisa si alguien intenta agendar una reunión en ese rango."""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="absences")
    start_date = models.DateField("desde")
    end_date = models.DateField("hasta")
    note = models.CharField("motivo", max_length=200, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-start_date"]
        verbose_name = "ausencia"
        verbose_name_plural = "ausencias"

    def __str__(self):
        return f"{self.user.get_username()} ausente {self.start_date}–{self.end_date}"

    def covers(self, day):
        return self.start_date <= day <= self.end_date


MOOD_CHOICES = [
    (1, "😞 Muy mal"), (2, "😕 Mal"), (3, "😐 Neutral"), (4, "🙂 Bien"), (5, "😄 Muy bien"),
]
WORKLOAD_CHOICES = [
    (1, "🪶 Muy ligera"), (2, "🙂 Ligera"), (3, "⚖️ Normal"), (4, "😰 Pesada"), (5, "🔥 Abrumadora"),
]


class PulseCheckIn(models.Model):
    """Check-in semanal de pulso de equipo: ánimo + carga percibida."""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="pulse_checkins")
    week_start = models.DateField()
    mood = models.IntegerField(choices=MOOD_CHOICES)
    workload = models.IntegerField(choices=WORKLOAD_CHOICES)
    note = models.CharField(max_length=300, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("user", "week_start")]
        ordering = ["-week_start"]

    def __str__(self):
        return f"{self.user.get_username()} · semana {self.week_start}"
