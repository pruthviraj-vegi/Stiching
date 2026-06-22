"""
Report app views.

Handles direct thermal printing for orders and measurements.
"""

from django.views.generic import View
from django.shortcuts import get_object_or_404, redirect
from django.contrib import messages

from order.models import Order, OrderItem

from base.decorators import RequiredPermissionMixin


# ─────────────────────────────────────────────
# THERMAL RECEIPT PRINTING (ESC/POS)
# ─────────────────────────────────────────────

class PrintOrderReceiptView(RequiredPermissionMixin, View):
    """
    Send order receipt directly to the ESC/POS thermal printer.

    POST /report/order/<pk>/print/
    """
    required_permission = "order.view_order"

    def post(self, request, pk):
        """Print order receipt to the thermal printer."""
        from django.http import JsonResponse
        from .printer import print_order_receipt

        order = get_object_or_404(
            Order.objects.select_related("customer"),
            pk=pk, is_deleted=False,
        )
        result = print_order_receipt(order)

        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            status_code = 200 if result["success"] else 502
            return JsonResponse(result, status=status_code)

        if result["success"]:
            messages.success(request, result["message"])
        else:
            messages.error(request, result["message"])

        next_url = request.POST.get("next") or request.META.get("HTTP_REFERER")
        if next_url:
            return redirect(next_url)
        return redirect("order:detail", pk=pk)


class PrintItemMeasurementsView(RequiredPermissionMixin, View):
    """
    Send order item measurements directly to the ESC/POS thermal printer.

    POST /report/item/<pk>/print/
    """
    required_permission = "order.view_orderitem"

    def post(self, request, pk):
        """Print item measurements to the thermal printer."""
        from django.http import JsonResponse
        from .printer import print_item_measurements

        item = get_object_or_404(
            OrderItem.objects.select_related(
                "order", "order__customer", "garment_type", "base_measurement"
            ),
            pk=pk, is_deleted=False,
        )
        result = print_item_measurements(item)

        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            status_code = 200 if result["success"] else 502
            return JsonResponse(result, status=status_code)

        if result["success"]:
            messages.success(request, result["message"])
        else:
            messages.error(request, result["message"])

        next_url = request.POST.get("next") or request.META.get("HTTP_REFERER")
        if next_url:
            return redirect(next_url)
        return redirect("order:item_detail", order_pk=item.order_id, pk=pk)
