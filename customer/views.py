"""
Views for the customer app.
Pure Django SSR with class-based views.
"""

from django.views.generic import ListView, CreateView, UpdateView, DeleteView
from django.urls import reverse_lazy
from django.http import HttpResponseRedirect
from django.contrib.auth import get_user_model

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
        
        if self.request.POST.get('_popup') or self.request.GET.get('_popup'):
            from django.shortcuts import render
            return render(self.request, 'customer/popup_response.html', {
                'customer_id': self.object.id,
                'customer_name': f"{self.object.name} - {self.object.phone_number}",
            })
            
        return response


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
        self.object.soft_delete()
        return HttpResponseRedirect(self.success_url)