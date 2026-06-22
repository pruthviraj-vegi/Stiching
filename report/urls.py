"""
URL configuration for the report app.
"""

from django.urls import path
from . import views

app_name = 'report'

urlpatterns = [
    path('order/<int:pk>/print/', views.PrintOrderReceiptView.as_view(), name='print_receipt'),
    path('item/<int:pk>/print/', views.PrintItemMeasurementsView.as_view(), name='print_measurements'),
]
