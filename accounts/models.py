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
        SUPERIOR = "superior", "Superior"

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    role = models.CharField("rol", max_length=20, choices=Role.choices, default=Role.COLABORADOR)
    team = models.ForeignKey(Team, on_delete=models.SET_NULL, null=True, blank=True,
                             related_name="members", verbose_name="equipo")
    manager = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="reports", verbose_name="superior directo")

    class Meta:
        verbose_name = "perfil"
        verbose_name_plural = "perfiles"

    def __str__(self):
        return f"{self.user.get_username()} ({self.get_role_display()})"

    @property
    def is_superior(self):
        return self.role == self.Role.SUPERIOR

    def visible_users(self):
        """Usuarios cuyas tareas/agenda puede ver este perfil (solo lectura)."""
        if self.is_superior:
            return User.objects.filter(is_active=True)
        if self.team_id:
            return User.objects.filter(is_active=True, profile__team_id=self.team_id)
        return User.objects.filter(pk=self.user_id)
