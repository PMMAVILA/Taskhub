from django.urls import path

from . import views

app_name = "dashboard"

urlpatterns = [
    path("", views.home, name="home"),
    path("mapa/", views.map_view, name="map"),
    path("mapa/datos/", views.map_data, name="map_data"),
    path("equipo/", views.team_board, name="team_board"),
    path("equipo/calendario/", views.team_calendar, name="team_calendar"),
    path("buscar/", views.search, name="search"),
    path("reportes/", views.reports, name="reports"),
    path("reportes/exportar/", views.reports_export, name="reports_export"),
    path("carga-trabajo/", views.workload, name="workload"),
    path("auditoria/", views.audit_log, name="audit_log"),
]
