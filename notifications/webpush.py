"""Envío de notificaciones push del navegador (Web Push API estándar,
funciona en Chrome/Edge/Firefox aunque la pestaña esté cerrada). Requiere
VAPID_PUBLIC_KEY/VAPID_PRIVATE_KEY configuradas; si no, no hace nada."""
import json

from django.conf import settings


def web_push_enabled():
    return bool(settings.VAPID_PUBLIC_KEY and settings.VAPID_PRIVATE_KEY)


def send_web_push(user, title, body, url=""):
    if not web_push_enabled():
        return
    try:
        from pywebpush import webpush, WebPushException
    except ImportError:
        return

    payload = json.dumps({"title": title, "body": body[:150], "url": url or "/"})
    for sub in list(user.push_subscriptions.all()):
        try:
            webpush(
                subscription_info={"endpoint": sub.endpoint,
                                   "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
                data=payload,
                vapid_private_key=settings.VAPID_PRIVATE_KEY,
                vapid_claims={"sub": f"mailto:{settings.VAPID_CONTACT_EMAIL}"},
            )
        except WebPushException as exc:
            status = getattr(exc.response, "status_code", None)
            if status in (404, 410):  # el navegador invalidó la suscripción
                sub.delete()
        except Exception:
            pass  # nunca debe romper el flujo que disparó la notificación
