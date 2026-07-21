from datetime import datetime

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.http import FileResponse, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from agenda.models import CalendarEvent
from agenda.services import absence_for, common_free_ranges
from integrations import services as integ_services
from integrations.models import GoogleAccount, NotionIntegration
from notifications.models import Notification, push
from . import emails as meeting_emails
from .forms import MeetingForm
from .models import MeetingAttachment


def _google_account_for(meeting, internal_attendees):
    """La cuenta Google desde la que se publica la reunión: preferimos la
    del organizador; si no tiene, usamos la de algún asistente interno."""
    account = GoogleAccount.objects.filter(owner=meeting.organizer).first()
    if account:
        return account
    return GoogleAccount.objects.filter(owner__in=internal_attendees).first()


@login_required
def common_schedule(request):
    """Cruza los rangos libres del organizador + asistentes elegidos para
    una fecha, y devuelve los huecos donde todos están disponibles."""
    date_str = request.GET.get("fecha", "")
    attendee_ids = [i for i in request.GET.get("attendees", "").split(",") if i.isdigit()]
    try:
        day = datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        return JsonResponse({"slots": []})
    visible_ids = set(request.user.profile.visible_users().values_list("pk", flat=True))
    attendees = list(User.objects.filter(pk__in=[i for i in attendee_ids if int(i) in visible_ids]))
    users = [request.user] + [a for a in attendees if a.pk != request.user.pk]
    ranges = common_free_ranges(users, day)
    slots = [{"start": timezone.localtime(s).strftime("%H:%M"),
             "end": timezone.localtime(e).strftime("%H:%M"),
             "start_iso": timezone.localtime(s).strftime("%Y-%m-%dT%H:%M"),
             "end_iso": timezone.localtime(e).strftime("%Y-%m-%dT%H:%M")}
            for s, e in ranges]
    absent = [u.get_full_name() or u.username for u in users if absence_for(u, day)]
    return JsonResponse({"slots": slots, "absent": absent})


@login_required
def create(request):
    preselect = User.objects.filter(username=request.GET.get("con", ""),
                                    is_active=True).first()
    if request.method == "POST":
        form = MeetingForm(request.POST, organizer=request.user)
        if form.is_valid():
            meeting = form.save(commit=False)
            meeting.organizer = request.user
            meeting.save()
            form.save_m2m()
            internal_attendees = list(meeting.attendees.all())
            _create_meeting(request, meeting, internal_attendees)
            for f in request.FILES.getlist("attachments"):
                if f.size <= settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024:
                    MeetingAttachment.objects.create(meeting=meeting, file=f, uploaded_by=request.user)
            messages.success(request, "Reunión agendada.")
            return redirect("agenda:agenda")
    else:
        initial = {}
        if preselect:
            initial["attendees"] = [preselect.pk]
        form = MeetingForm(organizer=request.user, initial=initial)
    return render(request, "meetings/create.html", {"form": form, "preselect": preselect})


@login_required
def attachment_download(request, pk):
    attachment = get_object_or_404(MeetingAttachment.objects.select_related("meeting"), pk=pk)
    meeting = attachment.meeting
    if request.user != meeting.organizer and request.user not in meeting.attendees.all():
        return HttpResponseForbidden()
    return FileResponse(attachment.file.open("rb"), as_attachment=True,
                        filename=attachment.filename())


def _create_meeting(request, meeting, internal_attendees):
    all_owners = [meeting.organizer] + internal_attendees
    external_emails = meeting.external_email_list()
    internal_emails = [a.email for a in internal_attendees if a.email]

    # --- Google Calendar: un solo evento con todos los invitados; Google se
    # encarga de mandar la invitación a cada correo (interno o externo).
    # Se hace primero para poder capturar el enlace de Meet, si se pidió. ---
    google_account = _google_account_for(meeting, internal_attendees)
    if google_account and integ_services.google_enabled():
        try:
            result = integ_services.create_google_event(
                google_account, title=meeting.title, start_at=meeting.start_at,
                end_at=meeting.end_at, location=meeting.location,
                description=meeting.description,
                attendee_emails=internal_emails + external_emails,
                video_call=meeting.video_call)
            meeting.google_synced = True
            meet_link = result.get("hangoutLink", "")
            if meet_link and not meeting.location:
                meeting.location = meet_link[:300]
        except Exception as exc:
            meeting.google_error = str(exc)[:300]
    else:
        # --- Sin Google conectado: invitación .ics por correo (funciona con
        # Outlook/Teams y cualquier cliente de correo) ---
        to_emails = internal_emails + external_emails
        meeting_emails.send_ics_invite(meeting, to_emails)
        meeting.ics_emails_sent = ", ".join(to_emails)[:500]

    all_names = [o.get_full_name() or o.username for o in all_owners] + external_emails
    for owner in all_owners:
        others = [n for n in all_names
                 if n != (owner.get_full_name() or owner.username)]
        CalendarEvent.objects.create(
            title=meeting.title, owner=owner, start_at=meeting.start_at, end_at=meeting.end_at,
            location=meeting.location, description=meeting.description,
            attendees_text=", ".join(others)[:500],
            source=CalendarEvent.Source.MANUAL, meeting=meeting)

    # --- Notion: una página por cada persona (organizador o asistente) que
    # tenga su base de datos conectada ---
    notion_names = []
    for owner in all_owners:
        integration = NotionIntegration.objects.filter(owner=owner).first()
        if integration:
            try:
                integ_services.create_notion_page(
                    integration, title=meeting.title, start_at=meeting.start_at,
                    end_at=meeting.end_at)
                notion_names.append(owner.get_full_name() or owner.username)
            except Exception:
                pass
    meeting.notion_synced_for = ", ".join(notion_names)[:300]
    meeting.save()

    # --- Notificaciones internas ---
    organizer_name = meeting.organizer.get_full_name() or meeting.organizer.username
    for attendee in internal_attendees:
        push(attendee, Notification.Kind.REUNION,
             f"{organizer_name} te invitó a la reunión: {meeting.title}",
             ref_id=meeting.pk, url="/agenda/")
        meeting_emails.notify_internal_attendee(meeting, attendee)