from django.contrib import admin

from .models import CalendarFeed, GoogleAccount, NotionIntegration, WebhookConfig


@admin.register(GoogleAccount)
class GoogleAccountAdmin(admin.ModelAdmin):
    list_display = ("owner", "account_email", "last_synced", "last_error")


@admin.register(CalendarFeed)
class CalendarFeedAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "kind", "last_synced", "last_error")


@admin.register(NotionIntegration)
class NotionIntegrationAdmin(admin.ModelAdmin):
    list_display = ("owner", "database_id", "last_synced", "last_error")


@admin.register(WebhookConfig)
class WebhookConfigAdmin(admin.ModelAdmin):
    list_display = ("owner", "kind", "last_error")
