from django.urls import path
from . import views

app_name = 'report'

urlpatterns = [
    path('order/<int:pk>/', views.OrderReportView.as_view(), name='order_report'),
    path('item/<int:pk>/', views.ItemReportView.as_view(), name='item_report'),
]
