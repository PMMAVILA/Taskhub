from django.urls import path

from . import views

app_name = "meetings"

urlpatterns = [
    path("nueva/", views.create, name="create"),
    path("adjunto/<int:pk>/", views.attachment_download, name="attachment_download"),
]
