"""
Views for the order app.
Pure Django SSR with class-based views.
"""

from django.views.generic import ListView, CreateView, UpdateView, DeleteView, DetailView, View, TemplateView
from django.urls import reverse_lazy, reverse
from django.http import HttpResponseRedirect, JsonResponse
from django.core.exceptions import PermissionDenied
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect
from django.contrib import messages
from django.contrib.auth import get_user_model

from django.db import models
from django.db.models import Count, Q
from django.db import transaction

from base.decorators import RequiredPermissionMixin

from .models import (
    Order, OrderItem,
    DesignWork, OrderService,
    Stage, OrderItemStageHistory,
)
from .forms import (
    OrderCreateForm, OrderUpdateForm,
    OrderItemForm,
    OrderItemMediaForm, OrderItemInstructionsForm,
    OrderItemMeasurementsForm,
    OrderServiceForm,
)
from .services import (
    workflow_svc,
    order_svc,
    order_item_svc,
    service_image_ops,
)


# ─────────────────────────────────────────────
# ORDER VIEWS
# ─────────────────────────────────────────────

class OrderListView(RequiredPermissionMixin, ListView):
    """List all active (non-deleted) orders."""

    required_permission = "order.view_order"
    model = Order
    template_name = "order/order/order_list.html"
    context_object_name = "orders"

    def get_queryset(self):
        status = self.request.GET.get('status', 'all')
        qs = (
            Order.objects
            .filter(is_deleted=False)
            .select_related("customer", "created_by")
            .annotate(
                item_count=Count("items", filter=Q(items__is_deleted=False))
            )
            .order_by("-created_at")
        )
        if status != 'all':
            qs = qs.filter(status=status)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["current_status"] = self.request.GET.get('status', 'all')
        return context

    def get(self, request, *args, **kwargs):
        if not self.get_queryset().exists():
            messages.info(request, "No orders found yet. Create a new order to get started.")
        return super().get(request, *args, **kwargs)


class OrderCreateView(RequiredPermissionMixin, CreateView):
    """Create a new order — only customer + notes. Invoice auto-generated, status=Draft."""

    required_permission = "order.add_order"
    model = Order
    form_class = OrderCreateForm
    template_name = "order/order/order_form.html"

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        response = super().form_valid(form)
        messages.success(self.request, f"Order '{self.object.invoice_number}' created successfully.")
        return response

    def form_invalid(self, form):
        messages.error(self.request, "Unable to create order. Please fix the form errors.")
        return super().form_invalid(form)

    def get_success_url(self):
        return reverse("order:detail", args=[self.object.pk])

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["page_title"] = "Create New Order"
        context["submit_label"] = "Create Order"
        return context


class OrderDetailView(RequiredPermissionMixin, DetailView):
    """Detail page showing order info and all its items."""

    required_permission = "order.view_order"
    model = Order
    template_name = "order/order/order_detail.html"
    context_object_name = "order"

    def get_queryset(self):
        return Order.objects.filter(is_deleted=False).select_related("customer", "created_by")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["items"] = (
            OrderItem.objects
            .filter(order=self.object, is_deleted=False)
            .select_related("garment_type", "base_measurement", "design_work", "current_stage")
            .prefetch_related("stage_history__assigned_to", "design_images")
            .order_by("created_at")
        )
        context["services"] = self.object.services.select_related("service_type").order_by("created_at")
        context["item_form"] = OrderItemForm()
        return context


class OrderUpdateView(RequiredPermissionMixin, UpdateView):
    """Update an existing order — status and notes only."""

    required_permission = "order.change_order"
    model = Order
    form_class = OrderUpdateForm
    template_name = "order/order/order_form.html"

    def get_queryset(self):
        return Order.objects.filter(is_deleted=False)

    def get_success_url(self):
        return reverse("order:detail", args=[self.object.pk])

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["page_title"] = "Edit Order"
        context["submit_label"] = "Save Changes"
        context["is_edit"] = True
        return context

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"Order '{self.object.invoice_number}' updated successfully.")
        return response

    def form_invalid(self, form):
        messages.error(self.request, "Unable to update order. Please fix the form errors.")
        return super().form_invalid(form)


class OrderDeleteView(RequiredPermissionMixin, DeleteView):
    """Soft-delete an order."""

    required_permission = "order.delete_order"
    model = Order
    template_name = "order/order/order_confirm_delete.html"
    success_url = reverse_lazy("order:list")

    def get_queryset(self):
        return Order.objects.filter(is_deleted=False)

    def form_valid(self, form):
        self.object = self.get_object()
        invoice = self.object.invoice_number
        self.object.soft_delete()
        messages.success(self.request, f"Order '{invoice}' deleted successfully.")
        return HttpResponseRedirect(self.success_url)


# ─────────────────────────────────────────────
# ORDER VIEWS
# ─────────────────────────────────────────────

class OrderConfirmView(RequiredPermissionMixin, View):
    """Confirm an order, changing its status from Draft to Confirmed."""
    required_permission = "order.change_order"

    def post(self, request, pk):
        """Confirm the order silently — no messages, no dialog."""
        order = get_object_or_404(Order, pk=pk, is_deleted=False)
        try:
            order_svc.confirm(order)
        except ValidationError:
            return redirect("order:detail", pk=pk)
        except Exception:
            return redirect("order:detail", pk=pk)
        return redirect("order:detail", pk=pk)


# ─────────────────────────────────────────────
# ORDER ITEM VIEWS (scoped to an order)
# ─────────────────────────────────────────────

class WorkListView(RequiredPermissionMixin, ListView):
    """List all works, filterable by status, sorted by urgency and date."""

    required_permission = "order.view_orderitem"
    model = OrderItem
    template_name = "order/order_item/work_list.html"
    context_object_name = "items"
    items_per_page = 8
    services_per_page = 8

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_superuser:
            raise PermissionDenied("Only superusers can view the work list.")
        return super().dispatch(request, *args, **kwargs)

    def get_queryset(self):
        status = self.request.GET.get('status', 'unassigned')

        # Base: all work items (not just ones with design work)
        qs = (
            OrderItem.objects
            .filter(is_deleted=False)
            .select_related(
                "order", "order__customer", "garment_type",
                "design_work", "current_stage",
            )
            .prefetch_related("stage_history__assigned_to")
        )

        if status == 'unassigned':
            # Items in active production stages (confirmed orders) with no worker assigned
            qs = qs.filter(
                order__status=Order.Status.CONFIRMED,
                is_delivered=False,
                current_stage__role__isnull=False,  # only stages that need a worker
            ).exclude(
                # Exclude items that already have an active assignment
                stage_history__stage=models.F("current_stage"),
                stage_history__completed_at__isnull=True,
                stage_history__assigned_to__isnull=False,
            )
        elif status == 'maggam':
            qs = qs.filter(design_work__work_type=DesignWork.WorkType.MAGGAM, is_delivered=False)
        elif status == 'machine':
            qs = qs.filter(design_work__work_type=DesignWork.WorkType.MACHINE, is_delivered=False)
        elif status == 'process':
            # Items still in a design stage (Maggam Work or Machine Work)
            qs = qs.filter(
                is_delivered=False,
                current_stage__name__in=["Maggam Work", "Machine Work"],
            )
        elif status == 'cutting':
            qs = qs.filter(current_stage__name="Cutting", is_delivered=False)
        elif status == 'stitching':
            qs = qs.filter(current_stage__name="Stitching", is_delivered=False)
        elif status == 'ready':
            qs = qs.filter(current_stage__name="Ready", is_delivered=False)
        elif status == 'delivered':
            qs = qs.filter(is_delivered=True)
        elif status == 'all':
            qs = qs.filter(is_delivered=False, current_stage__name__isnull=False)

        q = self.request.GET.get('q')
        if q:
            qs = qs.filter(
                Q(order__invoice_number__icontains=q) |
                Q(order__customer__name__icontains=q) |
                Q(garment_type__name__icontains=q) |
                Q(item_number__icontains=q)
            )

        return qs.order_by("-is_urgent", "delivery_date")

    def get_service_queryset(self):
        """Return the queryset of services for the current status tab."""
        status = self.request.GET.get('status', 'unassigned')

        qs = (
            OrderService.objects
            .filter(order__is_deleted=False)
            .select_related("order", "order__customer", "service_type")
        )

        if status == "delivered":
            qs = qs.filter(is_completed=True)
        else:
            # Show active/in-progress services for all non-delivered tabs.
            qs = qs.filter(is_completed=False)

        q = self.request.GET.get('q')
        if q:
            qs = qs.filter(
                Q(order__invoice_number__icontains=q) |
                Q(order__customer__name__icontains=q) |
                Q(service_type__name__icontains=q) |
                Q(notes__icontains=q)
            )

        return qs.order_by("delivery_date", "-created_at")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["current_status"] = self.request.GET.get('status', 'unassigned')
        context["search_query"] = self.request.GET.get('q', '')

        items_qs = self.get_queryset()
        services_qs = self.get_service_queryset()

        item_paginator = Paginator(items_qs, self.items_per_page)
        service_paginator = Paginator(services_qs, self.services_per_page)

        item_page_number = self.request.GET.get("item_page")
        service_page_number = self.request.GET.get("service_page")

        items_page_obj = item_paginator.get_page(item_page_number)
        services_page_obj = service_paginator.get_page(service_page_number)

        context["items"] = items_page_obj.object_list
        context["services"] = services_page_obj.object_list
        context["items_page_obj"] = items_page_obj
        context["services_page_obj"] = services_page_obj
        return context


class OrderItemDetailView(RequiredPermissionMixin, DetailView):
    """Detail view for an individual order item, showing all measurements, images, and notes."""

    required_permission = "order.view_orderitem"
    model = OrderItem
    template_name = "order/order_item/orderitem_detail.html"
    context_object_name = "item"

    def get_queryset(self):
        return (
            OrderItem.objects
            .filter(is_deleted=False, order_id=self.kwargs["order_pk"])
            .select_related("order", "order__customer", "garment_type", "base_measurement", "current_stage")
            .prefetch_related(
                "add_ons", "design_images",
                "stage_history__assigned_to",
                "base_measurement__values__field",
            )
        )
        
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["order"] = self.object.order

        # ── Permission: can user edit item details? ──
        user = self.request.user
        can_edit = user.has_perm("order.change_orderitem") or user.is_superuser
        context["can_edit_detail"] = can_edit and not self.object.is_delivered
        context["can_edit_design_work"] = can_edit and self.object.can_edit_design_work

        # Get design work (may not exist)
        try:
            context["design_work"] = self.object.design_work
        except DesignWork.DoesNotExist:
            context["design_work"] = None

        # ── Workflow stage data ──
        stage_history_qs = self.object.stage_history.select_related(
            "stage", "assigned_to"
        ).order_by("started_at")
        context["stage_history"] = stage_history_qs

        # Deduplicate assignments to show only the latest one per stage in Item Details
        unique_assignments = {}
        for h in stage_history_qs:
            if h.assigned_to_id:
                unique_assignments[h.stage_id] = h
        context["unique_assignments"] = sorted(unique_assignments.values(), key=lambda x: x.started_at)
        
        context["has_active_assignment"] = any(
            h.stage_id == self.object.current_stage_id 
            and h.completed_at is None 
            and h.assigned_to_id is not None
            for h in stage_history_qs
        )

        # Get all workflow steps for display
        if self.object.workflow:
            context["workflow_stages"] = self.object.workflow.get_ordered_stages()
        else:
            context["workflow_stages"] = []

        # Get eligible masters for current stage (from Groups)
        if self.object.current_stage and self.object.current_stage.role:
            context["stage_masters"] = get_user_model().objects.filter(
                is_active=True,
                groups=self.object.current_stage.role,
            )
        else:
            context["stage_masters"] = []

        return context


class OrderItemCreateView(RequiredPermissionMixin, CreateView):
    """Add an item to an order."""

    required_permission = "order.add_orderitem"
    model = OrderItem
    form_class = OrderItemForm
    template_name = "order/order_item/orderitem_form.html"

    def dispatch(self, request, *args, **kwargs):
        order = get_object_or_404(Order, pk=self.kwargs["order_pk"])
        if order.status != Order.Status.DRAFT:
            raise PermissionDenied("Cannot add items to an order that is not in Draft status.")
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['order'] = get_object_or_404(Order, pk=self.kwargs["order_pk"])
        return kwargs

    def get_initial(self):
        initial = super().get_initial()
        order_pk = self.kwargs.get("order_pk")
        
        # If this order already has items, prefill some common fields from the last added item
        last_item = OrderItem.objects.filter(order_id=order_pk).order_by('-pk').first()
        if last_item:
            if last_item.garment_type_id:
                initial['garment_type'] = last_item.garment_type_id
            if last_item.base_measurement_id:
                initial['base_measurement'] = last_item.base_measurement_id
            if last_item.delivery_date:
                initial['delivery_date'] = last_item.delivery_date
            if last_item.price:
                initial['price'] = last_item.price
                
        return initial

    def form_valid(self, form):
        form.instance.order_id = self.kwargs["order_pk"]
        try:
            with transaction.atomic():
                response = super().form_valid(form)
                order_item_svc.save_design_work(self.object, form.cleaned_data)
                order_item_svc.initialize_workflow(self.object)
                order_item_svc.save_addons_from_post(self.object, self.request.POST)
                order_item_svc.save_design_images(self.object, self.request.FILES.getlist("design_images"))
                # Recalculate order total after adding item
                self.object.order.recalculate_total()
            messages.success(self.request, "Order item added successfully.")
        except Exception:
            messages.error(self.request, "Unable to add order item. Please try again.")
            raise
        return response

    def form_invalid(self, form):
        messages.error(self.request, "Unable to add order item. Please fix the form errors.")
        return super().form_invalid(form)

    def get_success_url(self):
        return reverse("order:detail", args=[self.kwargs["order_pk"]])

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["order"] = Order.objects.get(pk=self.kwargs["order_pk"])
        context["page_title"] = "Add Order Item"
        context["submit_label"] = "Add Item"
        return context


# ─────────────────────────────────────────────
# ORDER ITEM DETAIL EDITING VIEWS
# Post-creation: add images, voice notes, design work,
# instructions, and measurements to an existing item.
# Each view is permission-gated with change_orderitem.
# ─────────────────────────────────────────────

class _ItemDetailEditMixin:
    """Shared guard: item must exist, not delivered."""

    def get_queryset(self):
        return OrderItem.objects.filter(is_deleted=False, order_id=self.kwargs["order_pk"])

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        if obj.is_delivered:
            raise PermissionDenied("Delivered items cannot be modified.")
        return obj

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["item"] = self.object
        context["order"] = self.object.order
        return context

    def get_success_url(self):
        return reverse("order:item_detail", args=[self.kwargs["order_pk"], self.object.pk])

    def form_invalid(self, form):
        for field, errors in form.errors.items():
            for error in errors:
                messages.error(self.request, f"{field}: {error}")
        return redirect(self.get_success_url())


class OrderItemAddMediaView(RequiredPermissionMixin, _ItemDetailEditMixin, UpdateView):
    """Upload sample image and/or cloth image for an item."""

    required_permission = "order.change_orderitem"
    model = OrderItem
    form_class = OrderItemMediaForm
    template_name = "order/order_item/orderitem_detail.html"

    def form_valid(self, form):
        response = super().form_valid(form)
        from .services import order_item_svc
        order_item_svc.save_design_images(self.object, self.request.FILES.getlist("design_images"))
        order_item_svc.delete_design_images(self.object, self.request.POST)
        messages.success(self.request, "Media updated.")
        return response


class OrderItemAddInstructionsView(RequiredPermissionMixin, _ItemDetailEditMixin, UpdateView):
    """Edit instructions (special notes, style notes) and voice note."""

    required_permission = "order.change_orderitem"
    model = OrderItem
    form_class = OrderItemInstructionsForm
    template_name = "order/order_item/orderitem_detail.html"

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, "Instructions updated.")
        return response


class OrderItemChangeMeasurementsView(RequiredPermissionMixin, _ItemDetailEditMixin, UpdateView):
    """Change the measurement profile linked to this item."""

    required_permission = "order.change_orderitem"
    model = OrderItem
    form_class = OrderItemMeasurementsForm
    template_name = "order/order_item/orderitem_detail.html"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['order'] = self.object.order
        return kwargs

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, "Measurement profile updated.")
        return response


class OrderItemDesignWorkView(RequiredPermissionMixin, _ItemDetailEditMixin, UpdateView):
    """Enable/disable and configure maggam/machine design work for an item."""

    required_permission = "order.change_orderitem"
    model = OrderItem
    template_name = "order/order_item/orderitem_detail.html"
    fields = []  # We handle design work via service layer + POST

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        try:
            dw = self.object.design_work
            context["design_work"] = dw
            context["has_design_work"] = True
        except DesignWork.DoesNotExist:
            context["design_work"] = None
            context["has_design_work"] = False
        return context

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        if not self.object.can_edit_design_work:
            raise PermissionDenied("Design work cannot be edited because it or subsequent processes have already been completed.")
        has_dw = request.POST.get("has_design_work") == "on"

        if has_dw:
            work_type = request.POST.get("design_work_type")
            amount = request.POST.get("design_amount") or 0
            design_image = request.FILES.get("design_image")

            if not work_type:
                messages.error(request, "Work type is required.")
                return redirect(self.get_success_url())

            try:
                amount = float(amount)
            except ValueError:
                amount = 0

            # Always pass is_update=True so get_or_create is used
            cleaned = {
                "has_design_work": True,
                "design_work_type": work_type,
                "design_amount": amount,
                "design_image": design_image,
            }
            with transaction.atomic():
                order_item_svc.save_design_work(self.object, cleaned, is_update=True)
                if not self.object.workflow:
                    order_item_svc.initialize_workflow(self.object)
                self.object.order.recalculate_total()
            messages.success(request, "Design work updated.")
        else:
            # Remove design work
            with transaction.atomic():
                order_item_svc.save_design_work(self.object, {"has_design_work": False}, is_update=True)
                self.object.order.recalculate_total()
            messages.success(request, "Design work removed.")

        return redirect(self.get_success_url())


class OrderItemUpdateView(RequiredPermissionMixin, UpdateView):
    """Update an order item."""

    required_permission = "order.change_orderitem"
    model = OrderItem
    form_class = OrderItemForm
    template_name = "order/order_item/orderitem_form.html"

    def get_queryset(self):
        return OrderItem.objects.filter(is_deleted=False, order_id=self.kwargs["order_pk"])

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['order'] = get_object_or_404(Order, pk=self.kwargs["order_pk"])
        return kwargs

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        if obj.order.status != Order.Status.DRAFT:
            raise PermissionDenied("Cannot modify items of an order that has been confirmed.")
        if obj.is_delivered:
            raise PermissionDenied("Delivered items cannot be modified.")
        return obj

    def form_valid(self, form):
        with transaction.atomic():
            response = super().form_valid(form)
            # Handle design work
            order_item_svc.save_design_work(self.object, form.cleaned_data, is_update=True)
            # Recreate addons
            self.object.add_ons.all().delete()
            order_item_svc.save_addons_from_post(self.object, self.request.POST)
            # Save new design images
            order_item_svc.save_design_images(self.object, self.request.FILES.getlist("design_images"))
            # Handle deleted design images
            order_item_svc.delete_design_images(self.object, self.request.POST)
            # Recalculate order total after updating item
            self.object.order.recalculate_total()
        messages.success(self.request, "Order item updated successfully.")
        return response

    def form_invalid(self, form):
        messages.error(self.request, "Unable to update order item. Please fix the form errors.")
        return super().form_invalid(form)

    def get_success_url(self):
        return reverse("order:detail", args=[self.kwargs["order_pk"]])

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["order"] = Order.objects.get(pk=self.kwargs["order_pk"])
        context["page_title"] = "Edit Order Item"
        context["submit_label"] = "Save Changes"
        return context


class OrderItemDeleteView(RequiredPermissionMixin, DeleteView):
    """Soft-delete an order item."""

    required_permission = "order.delete_orderitem"
    model = OrderItem
    template_name = "order/order_item/orderitem_confirm_delete.html"

    def get_queryset(self):
        return OrderItem.objects.filter(is_deleted=False, order_id=self.kwargs["order_pk"])

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        if obj.order.status != Order.Status.DRAFT:
            raise PermissionDenied("Cannot delete items of an order that has been confirmed.")
        if obj.is_delivered:
            raise PermissionDenied("Delivered items cannot be deleted.")
        return obj

    def get_success_url(self):
        return reverse("order:detail", args=[self.kwargs["order_pk"]])

    def form_valid(self, form):
        self.object = self.get_object()
        order = self.object.order
        self.object.soft_delete()
        # Recalculate order total after removing item
        order.recalculate_total()
        messages.success(self.request, "Order item deleted successfully.")
        return HttpResponseRedirect(self.get_success_url())


class OrderItemMeasurementsAPIView(RequiredPermissionMixin, View):
    """
    API endpoint that returns measurement data for an order item as JSON.
    Used by the detail page to refresh the measurements section without a page reload.
    
    GET /order/api/item/<pk>/measurements/
    """

    required_permission = "order.view_orderitem"

    def get(self, request, pk):
        item = get_object_or_404(OrderItem, pk=pk, is_deleted=False)

        profile = item.base_measurement
        if profile is None:
            return JsonResponse({
                "ok": True,
                "has_measurements": False,
                "profile_pk": None,
                "profile_label": None,
                "measurements": [],
            })

        values = (
            MeasurementValue.objects
            .filter(customer_measurement=profile)
            .select_related("field")
            .order_by("field__display_label")
        )

        measurements = [
            {
                "field_label": mv.field.display_label,
                "value": str(mv.value),
            }
            for mv in values
        ]

        return JsonResponse({
            "ok": True,
            "has_measurements": True,
            "profile_pk": profile.pk,
            "profile_label": profile.label,
            "measurements": measurements,
        })


class OrderItemMarkDeliveredView(RequiredPermissionMixin, View):
    """Mark an order item as delivered — checks stage system."""
    required_permission = "order.change_orderitem"

    def post(self, request, order_pk, pk):
        """Mark the order item as delivered."""
        item = get_object_or_404(OrderItem, pk=pk, order_id=order_pk, is_deleted=False)
        workflow_svc.mark_delivered(item)
        messages.success(request, "Order item marked as delivered.")
        return redirect("order:item_detail", order_pk=order_pk, pk=pk)


# ─────────────────────────────────────────────
# ORDER SERVICE VIEWS (scoped to an order)
# ─────────────────────────────────────────────

class OrderServiceCreateView(RequiredPermissionMixin, CreateView):
    """Add a service to an order."""
    required_permission = "order.add_orderservice"
    model = OrderService
    form_class = OrderServiceForm
    template_name = "order/order_service/orderservice_form.html"

    def dispatch(self, request, *args, **kwargs):
        order = get_object_or_404(Order, pk=self.kwargs["order_pk"])
        if order.status != Order.Status.DRAFT:
            raise PermissionDenied("Cannot add services to an order that is not in Draft status.")
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['order'] = get_object_or_404(Order, pk=self.kwargs["order_pk"])
        return kwargs

    def get_initial(self):
        initial = super().get_initial()
        order_pk = self.kwargs.get("order_pk")

        # Prefer existing service delivery date if present.
        last_service = (
            OrderService.objects
            .filter(order_id=order_pk, delivery_date__isnull=False)
            .order_by("-pk")
            .first()
        )
        if last_service and last_service.delivery_date:
            initial["delivery_date"] = last_service.delivery_date
            return initial

        # Else use the first order item that has a delivery date.
        first_item_with_date = (
            OrderItem.objects
            .filter(order_id=order_pk, is_deleted=False, delivery_date__isnull=False)
            .order_by("pk")
            .first()
        )
        if first_item_with_date and first_item_with_date.delivery_date:
            initial["delivery_date"] = first_item_with_date.delivery_date

        return initial

    def form_valid(self, form):
        form.instance.order_id = self.kwargs["order_pk"]
        with transaction.atomic():
            response = super().form_valid(form)
            service_image_ops.save_images(self.object, self.request.FILES.getlist("service_images"))
            self.object.order.recalculate_total()
        messages.success(self.request, "Order service added successfully.")
        return response

    def form_invalid(self, form):
        messages.error(self.request, "Unable to add order service. Please fix the form errors.")
        return super().form_invalid(form)

    def get_success_url(self):
        return reverse("order:detail", args=[self.kwargs["order_pk"]])

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["order"] = Order.objects.get(pk=self.kwargs["order_pk"])
        context["page_title"] = "Add Order Service"
        context["submit_label"] = "Add Service"
        return context


class OrderServiceDetailView(RequiredPermissionMixin, DetailView):
    """Detail view for an individual order service."""
    required_permission = "order.view_orderservice"
    model = OrderService
    template_name = "order/order_service/orderservice_detail.html"
    context_object_name = "service"

    def get_queryset(self):
        return (
            OrderService.objects
            .filter(order_id=self.kwargs["order_pk"])
            .select_related("order", "order__customer", "service_type")
            .prefetch_related("images")
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["order"] = self.object.order
        return context


class OrderServiceUpdateView(RequiredPermissionMixin, UpdateView):
    """Update an order service."""
    required_permission = "order.change_orderservice"
    model = OrderService
    form_class = OrderServiceForm
    template_name = "order/order_service/orderservice_form.html"

    def get_queryset(self):
        return OrderService.objects.filter(order_id=self.kwargs["order_pk"])

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['order'] = get_object_or_404(Order, pk=self.kwargs["order_pk"])
        return kwargs

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        if obj.order.status != Order.Status.DRAFT:
            raise PermissionDenied("Cannot modify services of an order that has been confirmed.")
        if obj.is_completed:
            raise PermissionDenied("Completed services cannot be modified.")
        return obj

    def form_valid(self, form):
        with transaction.atomic():
            response = super().form_valid(form)
            service_image_ops.save_images(self.object, self.request.FILES.getlist("service_images"))
            service_image_ops.delete_images(self.object, self.request.POST)
            self.object.order.recalculate_total()
        messages.success(self.request, "Order service updated successfully.")
        return response

    def form_invalid(self, form):
        messages.error(self.request, "Unable to update order service. Please fix the form errors.")
        return super().form_invalid(form)

    def get_success_url(self):
        return reverse("order:detail", args=[self.kwargs["order_pk"]])

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["order"] = Order.objects.get(pk=self.kwargs["order_pk"])
        context["page_title"] = "Edit Order Service"
        context["submit_label"] = "Save Changes"
        return context


class OrderServiceDeleteView(RequiredPermissionMixin, DeleteView):
    """Delete an order service."""
    required_permission = "order.delete_orderservice"
    model = OrderService
    template_name = "order/order_service/orderservice_confirm_delete.html"

    def get_queryset(self):
        return OrderService.objects.filter(order_id=self.kwargs["order_pk"])

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        if obj.order.status != Order.Status.DRAFT:
            raise PermissionDenied("Cannot delete services of an order that has been confirmed.")
        if obj.is_completed:
            raise PermissionDenied("Completed services cannot be deleted.")
        return obj

    def get_success_url(self):
        return reverse("order:detail", args=[self.kwargs["order_pk"]])

    def form_valid(self, form):
        self.object = self.get_object()
        order = self.object.order
        self.object.delete()  # OrderService doesn't subclass SoftDeleteModel according to models.py
        order.recalculate_total()
        messages.success(self.request, "Order service deleted successfully.")
        return HttpResponseRedirect(self.get_success_url())


class OrderServiceCompleteView(RequiredPermissionMixin, View):
    """Mark an order service as completed."""
    required_permission = "order.change_orderservice"

    def post(self, request, order_pk, pk):
        """Mark the order service as completed."""
        service = get_object_or_404(OrderService, pk=pk, order_id=order_pk)
        service.is_completed = True
        service.save(update_fields=["is_completed"])
        messages.success(request, "Order service marked as completed.")
        return redirect("order:detail", pk=order_pk)

# ─────────────────────────────────────────────
# GENERIC WORKFLOW VIEWS (dynamic stage system)
# ─────────────────────────────────────────────

class StageAssignView(RequiredPermissionMixin, View):
    """
    Generic view to assign a master to the current stage of an order item.
    Works with ANY stage — no hardcoded stage names needed.
    POST params: master_id (user to assign)
    """
    required_permission = "order.change_orderitem"

    def post(self, request, order_pk, pk):
        """Assign a master to the current stage of an order item."""
        item = get_object_or_404(OrderItem, pk=pk, order_id=order_pk, is_deleted=False)

        master_id = request.POST.get("master_id")
        if not master_id:
            raise PermissionDenied("No master selected.")

        master = get_object_or_404(get_user_model(), pk=master_id)
        try:
            allow_overwrite = request.user.is_superuser
            workflow_svc.assign_to_stage(item, master, allow_overwrite=allow_overwrite)
            messages.success(request, f"Assigned to {master.get_full_name() or master.username}.")
        except ValidationError as e:
            messages.error(request, e.message if hasattr(e, 'message') else str(e))
        except PermissionDenied as e:
            messages.error(request, str(e))

        next_url = request.POST.get("next") or request.GET.get("next")
        if next_url:
            return redirect(next_url)
        return redirect("order:item_detail", order_pk=order_pk, pk=pk)


class StagePromoteView(RequiredPermissionMixin, View):
    """
    Generic view to complete the current stage and move
    an order item to the next stage in its workflow.
    """
    required_permission = "order.change_orderitem"

    def post(self, request, order_pk, pk):
        """Complete the current stage and promote the item to the next stage."""
        item = get_object_or_404(OrderItem, pk=pk, order_id=order_pk, is_deleted=False)
        workflow_svc.promote_stage(item)
        messages.success(request, "Stage completed and promoted successfully.")

        next_url = request.POST.get("next") or request.GET.get("next")
        if next_url:
            return redirect(next_url)
        return redirect("order:item_detail", order_pk=order_pk, pk=pk)


# ─────────────────────────────────────────────
# WORKER DASHBOARD VIEW (Groups-based)
# ─────────────────────────────────────────────

class WorkerTasksView(RequiredPermissionMixin, TemplateView):
    """
    Dashboard for workers showing their current tasks and available work.
    Uses Django Groups to determine which stages a user can work on.
    Allows filtering by specific stages (e.g. Cutting, Stitching).
    """
    required_permission = "order.view_orderitem"
    template_name = "order/worker_tasks.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user

        # ── PRESENT WORKING (assigned to this user, not completed) ──
        present_tasks = OrderItemStageHistory.objects.filter(
            assigned_to=user,
            completed_at__isnull=True,
            order_item__is_deleted=False,
            stage=models.F("order_item__current_stage"),
        ).select_related(
            "stage", "order_item", "order_item__order",
            "order_item__order__customer", "order_item__garment_type",
            "order_item__base_measurement",
        ).prefetch_related(
            "order_item__design_images",
            "order_item__base_measurement__values__field",
        )

        # Sort: urgent first, then by delivery date ascending
        present_tasks = present_tasks.order_by(
            "-order_item__is_urgent", "order_item__delivery_date"
        )
        
        stage_filter = self.request.GET.get('stage')
        if stage_filter:
            present_tasks = present_tasks.filter(stage__name=stage_filter)
            
        q = self.request.GET.get('q')
        if q:
            present_tasks = present_tasks.filter(
                Q(order_item__order__invoice_number__icontains=q) |
                Q(order_item__order__customer__name__icontains=q) |
                Q(order_item__garment_type__name__icontains=q) |
                Q(order_item__item_number__icontains=q)
            )
            
        context["present_tasks"] = present_tasks

        # ── AVAILABLE FOR WORKING (based on user's Groups) ──
        user_groups = user.groups.all()

        # Find all stages this user can work on
        user_stages = Stage.objects.filter(role__in=user_groups)

        # Items at those stages that are unassigned
        available_items = OrderItem.objects.filter(
            is_deleted=False,
            order__status=Order.Status.CONFIRMED,
            current_stage__in=user_stages,
            # Only include items that are unassigned in their current stage
            stage_history__stage=models.F("current_stage"),
            stage_history__completed_at__isnull=True,
            stage_history__assigned_to__isnull=True,
        ).select_related(
            "order", "order__customer", "garment_type",
            "base_measurement", "current_stage",
        ).prefetch_related(
            "design_images", "base_measurement__values__field",
        ).distinct()

        if stage_filter:
            available_items = available_items.filter(current_stage__name=stage_filter)

        # Sort: urgent first, then by delivery date ascending
        available_items = available_items.order_by("-is_urgent", "delivery_date")

        if q:
            available_items = available_items.filter(
                Q(order__invoice_number__icontains=q) |
                Q(order__customer__name__icontains=q) |
                Q(garment_type__name__icontains=q) |
                Q(item_number__icontains=q)
            )

        context["available_items"] = available_items
        
        # Get stages for filtering
        present_stages = Stage.objects.filter(
            id__in=OrderItemStageHistory.objects.filter(
                assigned_to=user, completed_at__isnull=True
            ).values('stage_id')
        )
        context["filter_stages"] = (user_stages | present_stages).distinct()
        context["current_stage_filter"] = stage_filter
        context["search_query"] = q or ""

        return context


