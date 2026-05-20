"""
URL patterns for the garment app.
"""

from django.urls import path
from . import views

app_name = "garment"

urlpatterns = [
    # Garment Types
    path("", views.GarmentTypeListView.as_view(), name="list"),
    path("create/", views.GarmentTypeCreateView.as_view(), name="create"),
    path("<int:pk>/", views.GarmentTypeDetailView.as_view(), name="detail"),
    path("<int:pk>/update/", views.GarmentTypeUpdateView.as_view(), name="update"),
    path("<int:pk>/delete/", views.GarmentTypeDeleteView.as_view(), name="delete"),

    # Detail page actions — bulk link, quick create, unlink
    path("<int:pk>/bulk-link/", views.GarmentTypeBulkLinkView.as_view(), name="bulk_link"),
    path("<int:pk>/quick-create/", views.GarmentTypeQuickCreateFieldView.as_view(), name="quick_create"),
    path("<int:pk>/unlink/<int:link_pk>/", views.GarmentTypeUnlinkFieldView.as_view(), name="unlink_field"),

    # Measurement Fields
    path("measurements/", views.MeasurementFieldListView.as_view(), name="measurement_list"),
    path("measurements/create/", views.MeasurementFieldCreateView.as_view(), name="measurement_create"),
    path("measurements/<int:pk>/update/", views.MeasurementFieldUpdateView.as_view(), name="measurement_update"),
    path("measurements/<int:pk>/delete/", views.MeasurementFieldDeleteView.as_view(), name="measurement_delete"),

    # Garment ↔ Measurement Links
    path("links/", views.GarmentMeasurementFieldListView.as_view(), name="link_list"),
    path("links/create/", views.GarmentMeasurementFieldCreateView.as_view(), name="link_create"),
    path("links/<int:pk>/update/", views.GarmentMeasurementFieldUpdateView.as_view(), name="link_update"),
    path("links/<int:pk>/delete/", views.GarmentMeasurementFieldDeleteView.as_view(), name="link_delete"),
]
