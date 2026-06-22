"""
App configuration for the order app.
"""

from django.apps import AppConfig


class OrderConfig(AppConfig):
    """Django app configuration for the order app."""
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'order'
