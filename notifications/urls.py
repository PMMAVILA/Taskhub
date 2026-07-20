from django.urls import path

from . import views

app_name = "notifications"

urlpatterns = [
    path("", views.center, name="center"),
    path("poll/", views.poll, name="poll"),
    path("push/suscribir/", views.push_subscribe, name="push_subscribe"),
    path("push/desuscribir/", views.push_unsubscribe, name="push_unsubscribe"),
]
