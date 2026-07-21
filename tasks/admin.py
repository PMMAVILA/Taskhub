from django.contrib import admin

from .models import (Tag, Task, TaskAttachment, TaskComment, TaskCompletionLog, TaskGroup,
                     TaskSubitem, TaskTemplate)


@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    list_display = ("name", "color")


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "priority", "status", "due_date", "group", "deleted_at")
    list_filter = ("status", "priority", "team")
    search_fields = ("title",)

    def get_queryset(self, request):
        return Task.all_objects.all()  # el admin debe ver también las de la papelera


@admin.register(TaskGroup)
class TaskGroupAdmin(admin.ModelAdmin):
    list_display = ("id", "created_at")


@admin.register(TaskCompletionLog)
class TaskCompletionLogAdmin(admin.ModelAdmin):
    list_display = ("task", "user", "completed_at")


@admin.register(TaskComment)
class TaskCommentAdmin(admin.ModelAdmin):
    list_display = ("task", "author", "created_at")


@admin.register(TaskAttachment)
class TaskAttachmentAdmin(admin.ModelAdmin):
    list_display = ("task", "filename", "uploaded_by", "uploaded_at")


@admin.register(TaskSubitem)
class TaskSubitemAdmin(admin.ModelAdmin):
    list_display = ("task", "text", "done")


@admin.register(TaskTemplate)
class TaskTemplateAdmin(admin.ModelAdmin):
    list_display = ("name", "priority", "created_by")
