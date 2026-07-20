from django.urls import path

from . import views

app_name = "integrations"

urlpatterns = [
    path("", views.index, name="index"),
    path("tick/", views.tick, name="tick"),
    path("feeds/agregar/", views.add_feed, name="add_feed"),
    path("feeds/<int:pk>/sync/", views.sync_feed, name="sync_feed"),
    path("feeds/<int:pk>/eliminar/", views.delete_feed, name="delete_feed"),
    path("notion/guardar/", views.save_notion, name="save_notion"),
    path("notion/sync/", views.sync_notion, name="sync_notion"),
    path("notion/eliminar/", views.delete_notion, name="delete_notion"),
]
