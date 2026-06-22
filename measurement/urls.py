"""
URL patterns for the measurement app.
"""

from django.urls import path
from . import views

app_name = "measurement"

urlpatterns = [
    # AJAX endpoints
    path("api/fields/<int:garment_type_pk>/", views.MeasurementFieldsForGarmentView.as_view(), name="api_fields"),
    path("api/save/<int:customer_pk>/<int:garment_type_pk>/", views.SaveMeasurementsView.as_view(), name="api_save"),
    path("api/profile/<int:profile_pk>/", views.ViewMeasurementProfileView.as_view(), name="api_profile"),
    path("api/update/<int:profile_pk>/", views.UpdateMeasurementsView.as_view(), name="api_update"),
]
