"""
App configuration for the report app.
"""

from django.apps import AppConfig


class ReportConfig(AppConfig):
    """Django app configuration for the report app."""
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'report'
