"""
URL patterns for the base app.
"""

from django.urls import path
from django.contrib.auth.views import LogoutView
from . import views

app_name = "base"

urlpatterns = [
    path("", views.HomeView.as_view(), name="home"),
    path("login/", views.CustomLoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(next_page="base:login"), name="logout"),
]