from django.urls import path

from . import views

app_name = "integrations"

urlpatterns = [
    path("", views.index, name="index"),
    path("tick/", views.tick, name="tick"),
    path("feeds/agregar/", views.add_feed, name="add_feed"),
    path("feeds/<int:pk>/sync/", views.sync_feed, name="sync_feed"),
    path("feeds/<int:pk>/eliminar/", views.delete_feed, name="delete_feed"),
    path("google/conectar/", views.google_connect, name="google_connect"),
    path("google/callback/", views.google_callback, name="google_callback"),
    path("google/sync/", views.google_sync, name="google_sync"),
    path("google/desconectar/", views.google_disconnect, name="google_disconnect"),
    path("notion/guardar/", views.save_notion, name="save_notion"),
    path("notion/sync/", views.sync_notion, name="sync_notion"),
    path("notion/eliminar/", views.delete_notion, name="delete_notion"),
    path("webhook/guardar/", views.save_webhook, name="save_webhook"),
    path("webhook/eliminar/", views.delete_webhook, name="delete_webhook"),
]
