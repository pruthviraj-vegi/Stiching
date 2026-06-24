"""
URL patterns for the order app.
"""

from django.urls import path
from . import views

app_name = "order"

urlpatterns = [
    # Orders
    path("", views.OrderListView.as_view(), name="list"),
    path("works/", views.WorkListView.as_view(), name="work_list"),
    path("my-tasks/", views.WorkerTasksView.as_view(), name="my_tasks"),
    path("create/", views.OrderCreateView.as_view(), name="create"),
    path("<int:pk>/", views.OrderDetailView.as_view(), name="detail"),
    path("<int:pk>/update/", views.OrderUpdateView.as_view(), name="update"),
    path("<int:pk>/delete/", views.OrderDeleteView.as_view(), name="delete"),
    path("<int:pk>/confirm/", views.OrderConfirmView.as_view(), name="confirm"),

    # Order Items (scoped to order)
    path("<int:order_pk>/items/<int:pk>/", views.OrderItemDetailView.as_view(), name="item_detail"),
    path("api/item/<int:pk>/measurements/", views.OrderItemMeasurementsAPIView.as_view(), name="item_measurements_api"),
    path("<int:order_pk>/items/add/", views.OrderItemCreateView.as_view(), name="item_add"),
    path("<int:order_pk>/items/<int:pk>/edit/", views.OrderItemUpdateView.as_view(), name="item_update"),
    path("<int:order_pk>/items/<int:pk>/delete/", views.OrderItemDeleteView.as_view(), name="item_delete"),
    
    # Order Item detail-editing (post-creation)
    path("<int:order_pk>/items/<int:pk>/add-media/", views.OrderItemAddMediaView.as_view(), name="item_add_media"),
    path("<int:order_pk>/items/<int:pk>/instructions/", views.OrderItemAddInstructionsView.as_view(), name="item_instructions"),
    path("<int:order_pk>/items/<int:pk>/design-work/", views.OrderItemDesignWorkView.as_view(), name="item_design_work"),
    path("<int:order_pk>/items/<int:pk>/change-measurements/", views.OrderItemChangeMeasurementsView.as_view(), name="item_change_measurements"),
    
    path("<int:order_pk>/items/<int:pk>/mark-delivered/", views.OrderItemMarkDeliveredView.as_view(), name="item_mark_delivered"),
    
    # Generic Workflow Endpoints (new — dynamic stage system)
    path("<int:order_pk>/items/<int:pk>/assign-stage/", views.StageAssignView.as_view(), name="item_assign_stage"),
    path("<int:order_pk>/items/<int:pk>/promote-stage/", views.StagePromoteView.as_view(), name="item_promote_stage"),

    # Order Services
    path("<int:order_pk>/services/add/", views.OrderServiceCreateView.as_view(), name="service_add"),
    path("<int:order_pk>/services/<int:pk>/", views.OrderServiceDetailView.as_view(), name="service_detail"),
    path("<int:order_pk>/services/<int:pk>/edit/", views.OrderServiceUpdateView.as_view(), name="service_update"),
    path("<int:order_pk>/services/<int:pk>/delete/", views.OrderServiceDeleteView.as_view(), name="service_delete"),
    path("<int:order_pk>/services/<int:pk>/complete/", views.OrderServiceCompleteView.as_view(), name="service_complete"),
]
