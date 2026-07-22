from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from accounts.views import login_view, security_settings, verify_2fa_view
from dashboard.views import terms
from notifications.views import service_worker

urlpatterns = [
    path("admin/", admin.site.urls),
    path("sw.js", service_worker, name="service_worker"),
    path("login/", login_view, name="login"),
    path("verificar-2fa/", verify_2fa_view, name="verify_2fa"),
    path("cuenta/seguridad/", security_settings, name="security"),
    path("terminos/", terms, name="terms"),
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
