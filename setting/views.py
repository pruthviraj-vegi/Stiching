"""
Views for the setting app.
Pure Django SSR with class-based views.
"""

from django.views.generic import ListView, CreateView, UpdateView, DeleteView
from django.urls import reverse_lazy
from django.http import HttpResponseRedirect
from django.contrib import messages

from base.decorators import RequiredPermissionMixin

from .models import Shop
from .forms import ShopForm


class ShopListView(RequiredPermissionMixin, ListView):
    """List all shops."""

    required_permission = "setting.view_shop"
    model = Shop
    template_name = "setting/setting_list.html"
    context_object_name = "shops"

    def get(self, request, *args, **kwargs):
        queryset = self.get_queryset()
        if not queryset.exists():
            messages.info(request, "No shops found yet. Add your first shop.")
        return super().get(request, *args, **kwargs)


class ShopCreateView(RequiredPermissionMixin, CreateView):
    """Create a new shop."""

    required_permission = "setting.add_shop"
    model = Shop
    form_class = ShopForm
    template_name = "setting/setting_form.html"
    success_url = reverse_lazy("setting:list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["page_title"] = "Add Shop"
        context["submit_label"] = "Create Shop"
        return context

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"Shop '{self.object.name}' created successfully.")
        return response

    def form_invalid(self, form):
        messages.error(self.request, "Unable to create shop. Please fix the highlighted errors.")
        return super().form_invalid(form)


class ShopUpdateView(RequiredPermissionMixin, UpdateView):
    """Update an existing shop."""

    required_permission = "setting.change_shop"
    model = Shop
    form_class = ShopForm
    template_name = "setting/setting_form.html"
    success_url = reverse_lazy("setting:list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["page_title"] = "Edit Shop"
        context["submit_label"] = "Save Changes"
        return context

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"Shop '{self.object.name}' updated successfully.")
        return response

    def form_invalid(self, form):
        messages.error(self.request, "Unable to update shop. Please fix the highlighted errors.")
        return super().form_invalid(form)


class ShopDeleteView(RequiredPermissionMixin, DeleteView):
    """Soft-delete a shop."""

    required_permission = "setting.delete_shop"
    model = Shop
    template_name = "setting/setting_confirm_delete.html"
    success_url = reverse_lazy("setting:list")

    def form_valid(self, form):
        self.object = self.get_object()
        shop_name = self.object.name
        self.object.soft_delete()
        messages.success(self.request, f"Shop '{shop_name}' deleted successfully.")
        return HttpResponseRedirect(self.success_url)
