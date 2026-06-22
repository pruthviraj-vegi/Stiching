"""
App configuration for the measurement app.
"""

from django.apps import AppConfig


class MeasurementConfig(AppConfig):
    """Django app configuration for the measurement app."""
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'measurement'
