from django.urls import path

from . import views

app_name = "dashboard"

urlpatterns = [
    path("", views.home, name="home"),
    path("equipo/", views.team_board, name="team_board"),
    path("reportes/", views.reports, name="reports"),
]
