from django.core.mail import EmailMessage, send_mail
from django.utils import timezone

from .ics import build_invite_ics


def notify_internal_attendee(meeting, attendee):
    """Aviso simple (sin adjunto) a un asistente interno: su evento ya vive
    en su propia agenda de la app, esto es solo la notificación por correo."""
    if not attendee.email:
        return
    organizer_name = meeting.organizer.get_full_name() or meeting.organizer.username
    when = timezone.localtime(meeting.start_at).strftime("%d/%m/%Y %H:%M")
    send_mail(
        subject=f"[MDY TaskHub] Reunión: {meeting.title}",
        message=(f"{organizer_name} te invitó a una reunión.\n\n"
                 f"{meeting.title}\n{when}\n"
                 f"{'Ubicación: ' + meeting.location if meeting.location else ''}\n\n"
                 f"{meeting.description}"),
        from_email=None, recipient_list=[attendee.email], fail_silently=True)


def send_ics_invite(meeting, to_emails):
    """Envía la invitación .ics a Outlook/Teams y a invitados externos.
    Silencioso si no hay SMTP configurado (igual que el resto de correos
    de la app) o si algún correo individual falla."""
    if not to_emails:
        return
    organizer_email = meeting.organizer.email
    ics_content = build_invite_ics(meeting, organizer_email, to_emails)
    when = timezone.localtime(meeting.start_at).strftime("%d/%m/%Y %H:%M")
    organizer_name = meeting.organizer.get_full_name() or meeting.organizer.username
    body = (f"{organizer_name} te invita a: {meeting.title}\n\n"
            f"Fecha: {when}\n"
            f"{'Ubicación: ' + meeting.location if meeting.location else ''}\n\n"
            f"{meeting.description}\n\n"
            "Abre el archivo adjunto para agregarla a tu calendario (Outlook/Teams la "
            "reconoce automáticamente).")
    for email in to_emails:
        try:
            msg = EmailMessage(
                subject=f"Invitación: {meeting.title}", body=body,
                from_email=organizer_email or None, to=[email])
            msg.attach("invitacion.ics", ics_content, "text/calendar; method=REQUEST")
            msg.send(fail_silently=True)
        except Exception:
            pass  # un correo mal formado no debe tumbar la creación de la reunión
