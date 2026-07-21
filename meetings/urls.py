from django.urls import path

from . import views

app_name = "meetings"

urlpatterns = [
    path("nueva/", views.create, name="create"),
    path("horario-comun/", views.common_schedule, name="common_schedule"),
    path("adjunto/<int:pk>/", views.attachment_download, name="attachment_download"),
]
