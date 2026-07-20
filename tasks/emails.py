"""Correos de notificación. Si no hay SMTP configurado (EMAIL_HOST vacío),
Django usa el backend de consola y estos envíos son inofensivos."""
from django.core.mail import send_mail
from django.utils import timezone


def notify_assignment(task):
    """Aviso al responsable cuando otra persona le asigna una tarea."""
    if not task.owner.email or task.owner_id == task.assigned_by_id:
        return
    assigner = task.assigned_by.get_full_name() or task.assigned_by.get_username()
    due = (f"\nFecha límite: {timezone.localtime(task.due_date).strftime('%d/%m/%Y %H:%M')}"
           if task.due_date else "")
    send_mail(
        subject=f"[MDY TaskHub] Nueva tarea asignada: {task.title}",
        message=(f"{assigner} te asignó una tarea:\n\n"
                 f"{task.title}\n"
                 f"Prioridad: {task.get_priority_display()}{due}\n\n"
                 f"{task.description or ''}".strip()),
        from_email=None,  # usa DEFAULT_FROM_EMAIL
        recipient_list=[task.owner.email],
        fail_silently=True,
    )


def notify_mention(task, comment, mentioned_user):
    """Aviso al usuario mencionado con @ en un comentario."""
    if not mentioned_user.email:
        return
    author = comment.author.get_full_name() or comment.author.get_username()
    send_mail(
        subject=f"[MDY TaskHub] {author} te mencionó en: {task.title}",
        message=f'{author} escribió en "{task.title}":\n\n{comment.text}',
        from_email=None, recipient_list=[mentioned_user.email], fail_silently=True)


def notify_overdue(task):
    """Aviso al responsable cuando su tarea pasó la fecha límite."""
    if not task.owner.email:
        return
    send_mail(
        subject=f"[MDY TaskHub] Tarea vencida: {task.title}",
        message=(f"Tu tarea venció el "
                 f"{timezone.localtime(task.due_date).strftime('%d/%m/%Y %H:%M')}:\n\n"
                 f"{task.title}\n"
                 f"Prioridad: {task.get_priority_display()}\n\n"
                 f"Entra a completarla o reprograma su fecha límite."),
        from_email=None,
        recipient_list=[task.owner.email],
        fail_silently=True,
    )
