"""
Admin configuration for the order app.
Registers order-related models with the Django admin site.
"""

from django.contrib import admin
from .models import (
    Stage, Workflow, WorkflowStage,
    Order, OrderItem, DesignWork,
    OrderItemStageHistory, OrderItemAddOn, OrderItemDesignImage, ServiceType,
)


# ─────────────────────────────────────────────
# WORKFLOW ENGINE ADMIN
# ─────────────────────────────────────────────

class WorkflowStageInline(admin.TabularInline):
    """Inline admin for stages within a workflow."""
    model = WorkflowStage
    extra = 1
    ordering = ["order"]


@admin.register(Stage)
class StageAdmin(admin.ModelAdmin):
    """Admin for production stages."""

    list_display = ("name", "order", "role")
    ordering = ("order",)
    list_filter = ("role",)


@admin.register(Workflow)
class WorkflowAdmin(admin.ModelAdmin):
    """Admin for production workflows."""

    list_display = ("name",)
    inlines = [WorkflowStageInline]


# ─────────────────────────────────────────────
# ORDER ADMIN
# ─────────────────────────────────────────────

class OrderItemInline(admin.TabularInline):
    """Inline admin for order items within an order."""
    model = OrderItem
    extra = 0
    fields = ("garment_type", "workflow", "current_stage", "price", "is_urgent", "delivery_date", "is_delivered")
    readonly_fields = ("created_at",)


class DesignWorkInline(admin.StackedInline):
    """Inline admin for design work within an order item."""
    model = DesignWork
    extra = 0
    max_num = 1


class StageHistoryInline(admin.TabularInline):
    """Inline admin for stage history within an order item."""
    model = OrderItemStageHistory
    extra = 0
    fields = ("stage", "assigned_to", "started_at", "completed_at", "note")
    readonly_fields = ("started_at",)
    ordering = ("started_at",)


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    """Admin for orders."""

    list_display = ("invoice_number", "customer", "status", "total_amount", "order_date", "created_by")
    list_filter = ("status", "order_date")
    search_fields = ("invoice_number", "customer__name", "customer__phone_number")
    ordering = ("-created_at",)
    inlines = [OrderItemInline]


@admin.register(OrderItem)
class OrderItemAdmin(admin.ModelAdmin):
    """Admin for order items."""

    list_display = ("order", "garment_type", "workflow", "current_stage", "price", "is_urgent", "delivery_date", "is_delivered")
    list_filter = ("is_urgent", "is_delivered", "garment_type", "current_stage")
    search_fields = ("order__invoice_number",)
    ordering = ("-created_at",)
    inlines = [StageHistoryInline, DesignWorkInline]


@admin.register(OrderItemStageHistory)
class OrderItemStageHistoryAdmin(admin.ModelAdmin):
    """Admin for order item stage history."""

    list_display = ("order_item", "stage", "assigned_to", "started_at", "completed_at")
    list_filter = ("stage",)
    ordering = ("-started_at",)


@admin.register(DesignWork)
class DesignWorkAdmin(admin.ModelAdmin):
    """Admin for design work attached to order items."""

    list_display = ("order_item", "work_type", "created_at")
    list_filter = ("work_type",)
    ordering = ("-created_at",)


@admin.register(ServiceType)
class ServiceTypeAdmin(admin.ModelAdmin):
    """Admin for service types."""

    list_display = ("name", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("name",)
    ordering = ("name",)
