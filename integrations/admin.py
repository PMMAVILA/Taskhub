from django.contrib import admin

from .models import CalendarFeed, NotionIntegration


@admin.register(CalendarFeed)
class CalendarFeedAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "kind", "last_synced", "last_error")


@admin.register(NotionIntegration)
class NotionIntegrationAdmin(admin.ModelAdmin):
    list_display = ("owner", "database_id", "last_synced", "last_error")
