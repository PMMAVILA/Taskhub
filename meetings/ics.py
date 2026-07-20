"""Genera una invitación .ics (VEVENT/METHOD:REQUEST) que Outlook, Teams,
Apple Calendar o Gmail reconocen automáticamente como invitación a reunión,
sin necesitar una API propia de cada proveedor."""
import uuid
from django.utils import timezone


def _escape(text):
    return (text or "").replace("\\", "\\\\").replace(",", "\\,").replace(
        ";", "\\;").replace("\n", "\\n")


def _fmt(dt):
    return timezone.localtime(dt, timezone.get_default_timezone()).strftime("%Y%m%dT%H%M%S")


def build_invite_ics(meeting, organizer_email, attendee_emails):
    now = _fmt(timezone.now())
    uid = f"mdytaskhub-meeting-{meeting.pk}-{uuid.uuid4().hex[:8]}@mdy-taskhub"
    lines = [
        "BEGIN:VCALENDAR",
        "PRODID:-//MDY TaskHub//ES",
        "VERSION:2.0",
        "METHOD:REQUEST",
        "BEGIN:VEVENT",
        f"UID:{uid}",
        f"DTSTAMP:{now}",
        f"DTSTART:{_fmt(meeting.start_at)}",
        f"DTEND:{_fmt(meeting.end_at)}",
        f"SUMMARY:{_escape(meeting.title)}",
    ]
    if meeting.location:
        lines.append(f"LOCATION:{_escape(meeting.location)}")
    if meeting.description:
        lines.append(f"DESCRIPTION:{_escape(meeting.description)}")
    if organizer_email:
        lines.append(f"ORGANIZER:MAILTO:{organizer_email}")
    for email in attendee_emails:
        lines.append(f"ATTENDEE;RSVP=TRUE:MAILTO:{email}")
    lines += ["STATUS:CONFIRMED", "SEQUENCE:0", "END:VEVENT", "END:VCALENDAR"]
    return "\r\n".join(lines) + "\r\n"
