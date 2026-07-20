from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("", views.people, name="people"),
    path("<str:username>/", views.profile_detail, name="profile"),
]
