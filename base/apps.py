"""
App configuration for the base app.
Connects signal handlers on startup.
"""

from django.apps import AppConfig


class BaseConfig(AppConfig):
    """Django app configuration for the base app."""
    name = 'base'

    def ready(self):
        import base.signals  # noqa: F401 — connects signal handlers
