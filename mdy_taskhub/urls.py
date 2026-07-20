from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from notifications.views import service_worker

urlpatterns = [
    path("admin/", admin.site.urls),
    path("sw.js", service_worker, name="service_worker"),
    path("login/", auth_views.LoginView.as_view(template_name="accounts/login.html"), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("tareas/", include("tasks.urls")),
    path("agenda/", include("agenda.urls")),
    path("recompensas/", include("rewards.urls")),
    path("integraciones/", include("integrations.urls")),
    path("notificaciones/", include("notifications.urls")),
    path("reuniones/", include("meetings.urls")),
    path("personas/", include("accounts.urls")),
    path("", include("dashboard.urls")),
]
