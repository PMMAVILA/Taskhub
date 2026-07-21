from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("", views.people, name="people"),
    path("ausencias/", views.absences, name="absences"),
    path("ausencias/<int:pk>/eliminar/", views.absence_delete, name="absence_delete"),
    path("pulso/", views.pulse, name="pulse"),
    path("<str:username>/", views.profile_detail, name="profile"),
]
