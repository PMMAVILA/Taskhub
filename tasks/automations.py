"""Primeras automatizaciones (reglas fijas evaluadas en cada /integraciones/tick/).

No es un constructor de reglas personalizado todavía — son dos automatizaciones
concretas de alto valor. Extensible más adelante a reglas configurables."""
from datetime import timedelta

from django.contrib.auth.models import User
from django.utils import timezone

from notifications.models import Notification, push
from rewards import services as rewards_services
from .models import Task

ESCALATION_HOURS = 48
STREAK_ALERT_HOUR = 18  # hora local a partir de la cual se avisa de racha en riesgo
OVERLOAD_OVERDUE_THRESHOLD = 3
OVERLOAD_TOTAL_THRESHOLD = 8


def _escalate_overdue():
    """Si una tarea lleva más de 48h vencida, avisa también al superior directo
    del responsable (una sola vez por tarea)."""
    cutoff = timezone.now() - timedelta(hours=ESCALATION_HOURS)
    stale = (Task.objects.filter(due_date__lt=cutoff, escalated_notified=False)
             .exclude(status__in=[Task.Status.COMPLETADA, Task.Status.PROPUESTA])
             .select_related("owner", "owner__profile"))
    count = 0
    for task in stale:
        manager = task.owner.profile.manager
        if manager:
            owner_name = task.owner.get_full_name() or task.owner.username
            push(manager, Notification.Kind.ESCALADA,
                 f"{owner_name} tiene una tarea vencida hace más de 48h: {task.title}",
                 ref_id=task.pk, url="/reportes/")
        task.escalated_notified = True
        task.save(update_fields=["escalated_notified"])
        count += 1
    return count


def _warn_streaks_at_risk():
    """Por la tarde, si alguien con racha activa aún no completó nada hoy,
    le avisa para que no la pierda. Una sola vez por día (ref_id = fecha)."""
    now = timezone.localtime()
    if now.hour < STREAK_ALERT_HOUR:
        return 0
    today = now.date()
    ref_id = int(today.strftime("%Y%m%d"))
    count = 0
    for user in User.objects.filter(is_active=True):
        streak = rewards_services.current_streak(user)
        if streak >= 3 and today not in rewards_services.completion_dates(user):
            push(user, Notification.Kind.RACHA,
                 f"🔥 Tu racha de {streak} días está en riesgo — completa algo hoy antes "
                 f"de medianoche.", ref_id=ref_id, url="/recompensas/")
            count += 1
    return count


def _warn_overload_risk():
    """Si alguien acumula muchas tareas activas o vencidas, avisa a su
    superior directo — una vez por persona por día."""
    today = timezone.localdate()
    day_of_year = today.timetuple().tm_yday
    count = 0
    reports = (User.objects.filter(is_active=True, profile__manager__isnull=False)
              .select_related("profile__manager"))
    for report in reports:
        manager = report.profile.manager
        active = Task.objects.filter(owner=report).exclude(
            status__in=[Task.Status.COMPLETADA, Task.Status.PROPUESTA])
        total = active.count()
        overdue = sum(1 for t in active if t.is_overdue)
        if total >= OVERLOAD_TOTAL_THRESHOLD or overdue >= OVERLOAD_OVERDUE_THRESHOLD:
            report_name = report.get_full_name() or report.username
            extra = f", {overdue} vencidas" if overdue else ""
            push(manager, Notification.Kind.SOBRECARGA,
                 f"{report_name} tiene sobrecarga de trabajo ({total} tareas activas{extra})",
                 ref_id=report.pk * 1000 + day_of_year, url="/carga-trabajo/")
            count += 1
    return count


def run_automations():
    return {
        "escalated": _escalate_overdue(),
        "streak_alerts": _warn_streaks_at_risk(),
        "overload_alerts": _warn_overload_risk(),
    }
