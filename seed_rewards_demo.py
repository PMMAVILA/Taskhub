"""Completions históricas para probar rachas/puntos, y un ICS local de prueba."""
import os
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "mdy_taskhub.settings")
django.setup()

from datetime import timedelta
from pathlib import Path

from django.contrib.auth.models import User
from django.utils import timezone

from tasks.models import Task, TaskCompletionLog

paulo = User.objects.get(username="paulo")
maria = User.objects.get(username="maria")
now = timezone.now()

if TaskCompletionLog.objects.filter(user=paulo).count() < 5:
    for days_ago, title, prio in [
        (1, "Cierre de caja", Task.Priority.ALTA),
        (2, "Reporte diario", Task.Priority.MEDIA),
        (3, "Revisión de correos", Task.Priority.BAJA),
        (3, "Auditoría rápida", Task.Priority.ALTA),
    ]:
        when = now - timedelta(days=days_ago)
        t = Task.objects.create(title=title, owner=paulo, priority=prio,
                                status=Task.Status.COMPLETADA,
                                due_date=when + timedelta(hours=1), completed_at=when)
        TaskCompletionLog.objects.create(task=t, user=paulo, completed_at=when)
    when = now - timedelta(days=1)
    t = Task.objects.create(title="Actualizar inventario", owner=maria,
                            priority=Task.Priority.MEDIA, status=Task.Status.COMPLETADA,
                            completed_at=when)
    TaskCompletionLog.objects.create(task=t, user=maria, completed_at=when)

# ICS de prueba servido por el propio dev server en /static/test_calendar.ics
tomorrow = (now + timedelta(days=1)).strftime("%Y%m%dT100000")
in3days = (now + timedelta(days=3)).strftime("%Y%m%dT153000")
ics = f"""BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//Test//Test//ES
BEGIN:VEVENT
UID:test-evt-1@mdy
DTSTART:{tomorrow}
DTEND:{(now + timedelta(days=1)).strftime("%Y%m%dT110000")}
SUMMARY:Reunión externa (Google)
END:VEVENT
BEGIN:VEVENT
UID:test-evt-2@mdy
DTSTART:{in3days}
SUMMARY:Demo con cliente
END:VEVENT
END:VCALENDAR
"""
Path("static/test_calendar.ics").write_text(ics, encoding="utf-8")
print("Seed rewards OK + static/test_calendar.ics generado")
