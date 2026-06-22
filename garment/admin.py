"""
Admin configuration for the garment app.
"""

from django.contrib import admin
from .models import GarmentType, MeasurementField, GarmentMeasurementField


@admin.register(GarmentType)
class GarmentTypeAdmin(admin.ModelAdmin):
    """Admin for garment types."""

    list_display = ("name", "description", "created_at")
    search_fields = ("name",)
    ordering = ("name",)


@admin.register(MeasurementField)
class MeasurementFieldAdmin(admin.ModelAdmin):
    """Admin for measurement fields."""

    list_display = ("name", "display_label", "image", "description", "created_at")
    search_fields = ("name", "display_label")
    ordering = ("display_label",)


class GarmentMeasurementFieldInline(admin.TabularInline):
    """Inline admin for linking measurement fields to garment types."""
    model = GarmentMeasurementField
    extra = 1
    autocomplete_fields = ["field"]
    ordering = ["display_order"]


# Re-register GarmentType with inline
admin.site.unregister(GarmentType)


@admin.register(GarmentType)
class GarmentTypeWithFieldsAdmin(admin.ModelAdmin):
    """Admin for garment types — with measurement field inline."""

    list_display = ("name", "description", "created_at")
    search_fields = ("name",)
    ordering = ("name",)
    inlines = [GarmentMeasurementFieldInline]
