"""
Admin configuration for the customer app.
"""

from django.contrib import admin
from .models import Customer


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    """Admin for the Customer model."""
    list_display = ("name", "phone_number", "email", "gender", "created_at")
    search_fields = ("name", "phone_number", "email")
    list_filter = ("gender", "created_at")
    ordering = ("-created_at",)