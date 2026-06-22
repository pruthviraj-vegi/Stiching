"""
URL patterns for the setting app.
"""

from django.urls import path
from . import views

app_name = "setting"

urlpatterns = [
    path("", views.ShopListView.as_view(), name="list"),
    path("create/", views.ShopCreateView.as_view(), name="create"),
    path("<int:pk>/update/", views.ShopUpdateView.as_view(), name="update"),
    path("<int:pk>/delete/", views.ShopDeleteView.as_view(), name="delete"),
]
