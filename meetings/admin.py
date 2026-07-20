from django.contrib import admin

from .models import Meeting, MeetingAttachment


@admin.register(Meeting)
class MeetingAdmin(admin.ModelAdmin):
    list_display = ("title", "organizer", "start_at", "google_synced")
    filter_horizontal = ("attendees",)


@admin.register(MeetingAttachment)
class MeetingAttachmentAdmin(admin.ModelAdmin):
    list_display = ("meeting", "filename", "uploaded_by", "uploaded_at")
