"""Datos de prueba: python manage.py shell < seed_demo.py (o exec)."""
import os
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "mdy_taskhub.settings")
django.setup()

from datetime import timedelta

from django.contrib.auth.models import User
from django.utils import timezone

from accounts.models import Profile, Team
from agenda.models import CalendarEvent
from tasks.models import Task

team, _ = Team.objects.get_or_create(name="Operaciones")


def make_user(username, password, first, role, team=None, manager=None, staff=False):
    user, created = User.objects.get_or_create(username=username, defaults={
        "first_name": first, "is_staff": staff, "is_superuser": staff,
    })
    if created:
        user.set_password(password)
        user.save()
    p = user.profile
    p.role = role
    p.team = team
    p.manager = manager
    p.save()
    return user


admin = make_user("admin", "admin123", "Admin", Profile.Role.SUPERIOR, team, staff=True)
paulo = make_user("paulo", "demo1234", "Paulo", Profile.Role.COLABORADOR, team, manager=admin)
maria = make_user("maria", "demo1234", "María", Profile.Role.COLABORADOR, team, manager=admin)

now = timezone.now()
if not Task.objects.exists():
    Task.objects.create(title="Inventario semanal", owner=paulo, assigned_by=admin, team=team,
                        priority=Task.Priority.ALTA, due_date=now + timedelta(minutes=45))
    Task.objects.create(title="Organizar reportes de ventas", owner=paulo, team=team,
                        priority=Task.Priority.MEDIA, due_date=now + timedelta(days=1))
    Task.objects.create(title="Llamada con proveedor", owner=paulo, team=team,
                        priority=Task.Priority.ALTA, status=Task.Status.EN_PROGRESO,
                        due_date=now + timedelta(hours=3))
    Task.objects.create(title="Enviar pago a logística", owner=paulo, team=team,
                        priority=Task.Priority.BAJA, due_date=now - timedelta(hours=2))
    t = Task.objects.create(title="Reunión diaria de equipo", owner=paulo, team=team,
                            priority=Task.Priority.MEDIA, due_date=now - timedelta(hours=5))
    t.mark_completed()
    Task.objects.create(title="Revisar métricas del mes", owner=maria, team=team,
                        priority=Task.Priority.ALTA, due_date=now + timedelta(hours=6))
    Task.objects.create(title="Actualizar manual de procesos", owner=maria, team=team,
                        priority=Task.Priority.BAJA, status=Task.Status.EN_PROGRESO)
    CalendarEvent.objects.create(title="Reunión con gerencia", owner=paulo,
                                 start_at=now + timedelta(days=1, hours=2),
                                 end_at=now + timedelta(days=1, hours=3))
    CalendarEvent.objects.create(title="Capacitación interna", owner=paulo,
                                 start_at=now + timedelta(days=3))

print("Seed OK: usuarios admin/admin123, paulo/demo1234, maria/demo1234")
