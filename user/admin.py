"""
Admin configuration for the user app.
"""

from django.contrib import admin
from .models import CustomUser

@admin.register(CustomUser)
class CustomUserAdmin(admin.ModelAdmin):
    """Admin for the CustomUser model."""
    list_display = ("phone_number", "first_name", "last_name", "profile_id", "is_staff", "date_joined")
    search_fields = ("phone_number", "first_name", "last_name", "profile_id")
    list_filter = ("is_staff", "date_joined")
    ordering = ("-date_joined",)

