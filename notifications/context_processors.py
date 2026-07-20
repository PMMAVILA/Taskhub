from tasks.models import Task


def badges(request):
    """Contadores para el sidebar (campana y buzón de propuestas)."""
    if not request.user.is_authenticated:
        return {}
    return {
        "unread_notifications": request.user.notifications.filter(read=False).count(),
        "pending_proposals": Task.objects.filter(owner=request.user,
                                                 status=Task.Status.PROPUESTA).count(),
    }
