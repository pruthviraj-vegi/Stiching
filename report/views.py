"""
This app handles the order management functionality.
"""

from django.views.generic import DetailView
from order.models import Order, OrderItem

class OrderReportView(DetailView):
    """
    Order report view for displaying order details.
    """
    model = Order
    template_name = 'report/order_report.html'
    context_object_name = 'order'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['items'] = self.object.items.filter(is_deleted=False).prefetch_related('garment_type')
        context['services'] = self.object.services.all().select_related('service_type')
        return context

class ItemReportView(DetailView):
    """
    Item report view for displaying item details.
    """
    model = OrderItem
    template_name = 'report/item_report.html'
    context_object_name = 'item'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if self.object.base_measurement:
            context['measurements'] = self.object.base_measurement.values.all().select_related('field')
        else:
            context['measurements'] = []
        return context
