from django.urls import path

from . import views

app_name = "tasks"

urlpatterns = [
    path("", views.board, name="board"),
    path("gantt/", views.gantt, name="gantt"),
    path("nueva/", views.create, name="create"),
    path("papelera/", views.trash, name="trash"),
    path("papelera/<int:pk>/restaurar/", views.restore, name="restore"),
    path("papelera/<int:pk>/purgar/", views.purge, name="purge"),
    path("plantillas/", views.templates, name="templates"),
    path("plantillas/<int:pk>/usar/", views.template_apply, name="template_apply"),
    path("plantillas/<int:pk>/eliminar/", views.template_delete, name="template_delete"),
    path("<int:pk>/", views.detail, name="detail"),
    path("<int:pk>/editar/", views.edit, name="edit"),
    path("<int:pk>/adjuntar/", views.attachment_upload, name="attachment_upload"),
    path("adjunto/<int:pk>/", views.attachment_download, name="attachment_download"),
    path("<int:pk>/subitem/agregar/", views.subitem_add, name="subitem_add"),
    path("subitem/<int:pk>/toggle/", views.subitem_toggle, name="subitem_toggle"),
    path("subitem/<int:pk>/eliminar/", views.subitem_delete, name="subitem_delete"),
    path("<int:pk>/estado/<str:status>/", views.set_status, name="set_status"),
    path("<int:pk>/tiempo/iniciar/", views.time_start, name="time_start"),
    path("<int:pk>/tiempo/detener/", views.time_stop, name="time_stop"),
    path("<int:pk>/eliminar/", views.delete, name="delete"),
    path("historial/", views.history, name="history"),
    path("propuestas/", views.proposals, name="proposals"),
    path("propuestas/<int:pk>/<str:decision>/", views.proposal_decide, name="proposal_decide"),
]
