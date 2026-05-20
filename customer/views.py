"""
Views for the customer app.
Pure Django SSR with class-based views.
"""

from django.views.generic import ListView, CreateView, UpdateView, DeleteView
from django.urls import reverse_lazy
from django.http import HttpResponseRedirect
from django.contrib.auth import get_user_model
from django.contrib import messages

from base.decorators import RequiredPermissionMixin

from .models import Customer
from .forms import CustomerForm

User = get_user_model()


class CustomerListView(RequiredPermissionMixin, ListView):
    """List all active (non-deleted) customers."""

    required_permission = "customer.view_customer"
    model = Customer
    template_name = "customer/customer_list.html"
    context_object_name = "customers"

    def get_queryset(self):
        return Customer.objects.filter(is_deleted=False)

    def get(self, request, *args, **kwargs):
        queryset = self.get_queryset()
        if not queryset.exists():
            messages.info(request, "No customer data found yet. Create your first customer.")
        return super().get(request, *args, **kwargs)


class CustomerCreateView(RequiredPermissionMixin, CreateView):
    """Create a new customer."""

    required_permission = "customer.add_customer"
    model = Customer
    form_class = CustomerForm
    template_name = "customer/customer_form.html"
    success_url = reverse_lazy("customer:list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["page_title"] = "Add Customer"
        context["submit_label"] = "Create Customer"
        if self.request.GET.get('_popup') or self.request.POST.get('_popup'):
            context["base_template"] = "popup_base.html"
            context["is_popup"] = True
        return context

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        response = super().form_valid(form)
        messages.success(self.request, f"Customer '{self.object.name}' created successfully.")
        
        if self.request.POST.get('_popup') or self.request.GET.get('_popup'):
            from django.shortcuts import render
            return render(self.request, 'customer/popup_response.html', {
                'customer_id': self.object.id,
                'customer_name': f"{self.object.name} - {self.object.phone_number}",
            })
            
        return response

    def form_invalid(self, form):
        messages.error(self.request, "Unable to create customer. Please fix the highlighted errors.")
        return super().form_invalid(form)


class CustomerUpdateView(RequiredPermissionMixin, UpdateView):
    """Update an existing customer."""

    required_permission = "customer.change_customer"
    model = Customer
    form_class = CustomerForm
    template_name = "customer/customer_form.html"
    success_url = reverse_lazy("customer:list")

    def get_queryset(self):
        return Customer.objects.filter(is_deleted=False)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["page_title"] = "Edit Customer"
        context["submit_label"] = "Save Changes"
        return context

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"Customer '{self.object.name}' updated successfully.")
        return response

    def form_invalid(self, form):
        messages.error(self.request, "Unable to update customer. Please fix the highlighted errors.")
        return super().form_invalid(form)


class CustomerDeleteView(RequiredPermissionMixin, DeleteView):
    """Soft-delete a customer (never hard delete)."""

    required_permission = "customer.delete_customer"
    model = Customer
    template_name = "customer/customer_confirm_delete.html"
    success_url = reverse_lazy("customer:list")

    def get_queryset(self):
        return Customer.objects.filter(is_deleted=False)

    def form_valid(self, form):
        self.object = self.get_object()
        customer_name = self.object.name
        self.object.soft_delete()
        messages.success(self.request, f"Customer '{customer_name}' deleted successfully.")
        return HttpResponseRedirect(self.success_url)
