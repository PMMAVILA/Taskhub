from django.urls import path

from . import views

app_name = "tasks"

urlpatterns = [
    path("", views.board, name="board"),
    path("nueva/", views.create, name="create"),
    path("<int:pk>/editar/", views.edit, name="edit"),
    path("<int:pk>/estado/<str:status>/", views.set_status, name="set_status"),
    path("<int:pk>/eliminar/", views.delete, name="delete"),
    path("historial/", views.history, name="history"),
    path("propuestas/", views.proposals, name="proposals"),
    path("propuestas/<int:pk>/<str:decision>/", views.proposal_decide, name="proposal_decide"),
]
