from django.contrib import admin

from .models import Task, TaskCompletionLog


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "priority", "status", "due_date")
    list_filter = ("status", "priority", "team")
    search_fields = ("title",)


@admin.register(TaskCompletionLog)
class TaskCompletionLogAdmin(admin.ModelAdmin):
    list_display = ("task", "user", "completed_at")
