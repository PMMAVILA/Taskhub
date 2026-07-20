from django.urls import path

from . import views

app_name = "agenda"

urlpatterns = [
    path("", views.agenda, name="agenda"),
    path("evento/<int:pk>/", views.event_detail, name="event_detail"),
]
