"""
View file for base app
"""
import datetime
import calendar
from django.contrib.auth.views import LoginView
from django.utils.http import url_has_allowed_host_and_scheme
from django.contrib import messages
from django.urls import reverse, reverse_lazy
from django.views.generic import TemplateView
from django.http import JsonResponse
from django.views import View
from django.db.models import Q

from base.decorators import RequiredPermissionMixin

from .forms import CustomLoginForm


# Create your views here.


class HomeView(RequiredPermissionMixin, TemplateView):
    """Dashboard home page."""

    required_permission = "user.view_user"
    template_name = "base/home.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        # Import models locally to avoid circular imports
        from order.models import Order  # pylint: disable=import-outside-toplevel

        orders_qs = Order.objects.filter(is_deleted=False)

        context["total_orders"] = orders_qs.count()
        context["pending_orders"] = orders_qs.filter(status=Order.Status.DRAFT).count()
        context["active_orders"] = orders_qs.filter(
            status__in=[Order.Status.CONFIRMED, Order.Status.COMPLETED]
        ).count()
        context["completed_orders"] = orders_qs.filter(status=Order.Status.DELIVERED).count()
        context["recent_orders"] = orders_qs.select_related("customer").order_by("-created_at")[:5]

        # Month-over-month stats for trend arrows
        import datetime  # pylint: disable=import-outside-toplevel
        today = datetime.date.today()
        first_of_month = today.replace(day=1)
        # Previous month
        prev_month_end = first_of_month - datetime.timedelta(days=1)
        prev_month_start = prev_month_end.replace(day=1)

        this_month_orders = orders_qs.filter(order_date__gte=first_of_month).count()
        prev_month_orders = orders_qs.filter(
            order_date__gte=prev_month_start, order_date__lt=first_of_month
        ).count()

        if prev_month_orders > 0:
            context["orders_trend"] = round(
                (this_month_orders - prev_month_orders) / prev_month_orders * 100
            )
        else:
            context["orders_trend"] = 0

        this_month_active = orders_qs.filter(
            status__in=[Order.Status.CONFIRMED, Order.Status.COMPLETED],
            order_date__gte=first_of_month,
        ).count()
        prev_month_active = orders_qs.filter(
            status__in=[Order.Status.CONFIRMED, Order.Status.COMPLETED],
            order_date__gte=prev_month_start,
            order_date__lt=first_of_month,
        ).count()

        if prev_month_active > 0:
            context["active_trend"] = round(
                (this_month_active - prev_month_active) / prev_month_active * 100
            )
        else:
            context["active_trend"] = 0

        context["user"] = self.request.user
        return context


class CalendarView(RequiredPermissionMixin, TemplateView):
    """Calendar page."""

    required_permission = "order.view_order"
    template_name = "base/calendar.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        # Get year and month from GET parameters, default to today
        today = datetime.date.today()
        try:
            year = int(self.request.GET.get("year", today.year))
            month = int(self.request.GET.get("month", today.month))
        except ValueError:
            year = today.year
            month = today.month

        # Normalize month boundaries
        if month < 1:
            month = 12
            year -= 1
        elif month > 12:
            month = 1
            year += 1

        context["year"] = year
        context["month"] = month
        context["month_0"] = month - 1

        # Calculate start and end dates of the month
        _, num_days = calendar.monthrange(year, month)
        start_date = datetime.date(year, month, 1)
        end_date = datetime.date(year, month, num_days)

        # Import models locally to avoid circular imports
        from order.models import OrderItem, OrderService  # pylint: disable=import-outside-toplevel

        # Fetch all OrderItems due in this month
        order_items = OrderItem.objects.filter(
            is_deleted=False,
            delivery_date__range=(start_date, end_date)
        ).select_related("order", "order__customer", "garment_type", "current_stage")

        # Fetch all OrderServices due in this month
        order_services = OrderService.objects.filter(
            order__is_deleted=False,
            delivery_date__range=(start_date, end_date)
        ).select_related("order", "order__customer", "service_type")

        # Build date dict initialized for each day of the month
        calendar_data = {}
        for day in range(1, num_days + 1):
            key = f"{year}-{month:02d}-{day:02d}"
            calendar_data[key] = {
                "amount": 0,
                "completed": 0,
                "events": []
            }

        # Process Order Items
        for item in order_items:
            key = item.delivery_date.strftime("%Y-%m-%d")
            if key not in calendar_data:
                continue

            # Classify status (Ready or Delivered is completed, everything else is in process)
            is_done = item.is_delivered or (
                item.current_stage and item.current_stage.name in ["Ready", "Delivered"]
            )

            status_text = "Ready" if (item.current_stage and item.current_stage.name == "Ready") else (
                "Delivered" if item.is_delivered else item.overall_status_display
            )

            event = {
                "time": f"Item: {item.item_number or item.order.invoice_number}",
                "title": f"{item.garment_type.name} ({status_text})",
                "sub": item.order.customer.name,
                "type": "success" if is_done else "danger",
                "url": reverse("order:item_detail", args=[item.order_id, item.pk])
            }

            calendar_data[key]["amount"] += 1
            if is_done:
                calendar_data[key]["completed"] += 1
            calendar_data[key]["events"].append(event)

        # Process Order Services
        for service in order_services:
            key = service.delivery_date.strftime("%Y-%m-%d")
            if key not in calendar_data:
                continue

            event = {
                "time": f"Service: {service.order.invoice_number}",
                "title": f"{service.service_type.name} ({'Completed' if service.is_completed else 'In Process'})",
                "sub": service.order.customer.name,
                "type": "success" if service.is_completed else "danger",
                "url": reverse("order:service_detail", args=[service.order_id, service.pk])
            }

            calendar_data[key]["amount"] += 1
            if service.is_completed:
                calendar_data[key]["completed"] += 1
            calendar_data[key]["events"].append(event)

        # Serialize to JSON script context
        context["calendar_data"] = {
            "year": year,
            "month": month - 1,  # 0-based for JS
            "data": calendar_data
        }

        context["user"] = self.request.user
        return context


class CalendarStatsAPIView(RequiredPermissionMixin, View):
    """API endpoint to get overall calendar tasks/deliveries statistics."""
    required_permission = "order.view_order"

    def get(self, request, *args, **kwargs):
        """Return overall calendar task and delivery statistics as JSON."""
        # Import models locally to avoid circular imports
        from order.models import OrderItem, OrderService  # pylint: disable=import-outside-toplevel

        total_items = OrderItem.objects.filter(is_deleted=False).count()
        completed_items = OrderItem.objects.filter(
            is_deleted=False
        ).filter(
            Q(is_delivered=True) | Q(current_stage__name__in=["Ready", "Delivered"])
        ).distinct().count()

        total_services = OrderService.objects.filter(order__is_deleted=False).count()
        completed_services = OrderService.objects.filter(
            order__is_deleted=False,
            is_completed=True
        ).count()

        overall_total = total_items + total_services
        overall_completed = completed_items + completed_services
        overall_pct = (overall_completed / overall_total * 100) if overall_total > 0 else 0

        return JsonResponse({
            "overall_total": overall_total,
            "overall_completed": overall_completed,
            "overall_pct": round(overall_pct, 1)
        })



class CustomLoginView(LoginView):
    """Handle user login with remember-me and safe redirect support."""

    form_class = CustomLoginForm
    template_name = "base/login.html"
    redirect_authenticated_user = True

    def get_success_url(self):
        """
        Redirect to the exact page after login.
        Priority:
        1. 'next' parameter from POST request (form submission)
        2. 'next' URL parameter from GET request
        3. 'next' stored in session (by middleware)
        4. Default to home page
        """
        redirect_url = self.request.POST.get("next") or self.request.GET.get("next")

        # If not in GET/POST, check session (stored by middleware)
        if not redirect_url:
            redirect_url = self.request.session.get("next")
            # Clean up session after retrieving
            if redirect_url:
                del self.request.session["next"]

        # Validate the redirect URL for security
        if redirect_url:
            # Check if URL is safe (same host, allowed scheme)
            if url_has_allowed_host_and_scheme(redirect_url, allowed_hosts=None):
                return redirect_url

        # Default to home page
        return reverse_lazy("base:home")

    def form_valid(self, form):
        remember = form.cleaned_data.get("remember")
        if not remember:
            # Set session to expire when browser closes
            self.request.session.set_expiry(0)

        # Call parent form_valid to handle login
        response = super().form_valid(form)

        # Add success message
        messages.success(self.request, f"Welcome back, {self.request.user.full_name}!")

        return response

    def form_invalid(self, form):
        # Add error message for invalid login
        messages.error(
            self.request, "Invalid phone number or password. Please try again."
        )

        print(form.errors)

        return super().form_invalid(form)

