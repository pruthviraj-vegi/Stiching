"""
Views for the user app.
Pure Django SSR with class-based views — no DRF, no serializers, no ViewSets.
"""

from django.views.generic import ListView, CreateView, UpdateView, DeleteView
from django.urls import reverse_lazy
from django.http import HttpResponseRedirect

from base.decorators import RequiredPermissionMixin

from .models import CustomUser
from .forms import CustomUserForm, CustomUserCreateForm


class UserListView(RequiredPermissionMixin, ListView):
    """List all active (non-deleted) users."""

    required_permission = "user.view_customuser"
    model = CustomUser
    template_name = "user/user_list.html"
    context_object_name = "users"

    def get_queryset(self):
        return CustomUser.objects.filter(is_deleted=False)


class UserCreateView(RequiredPermissionMixin, CreateView):
    """Create a new user."""

    required_permission = "user.add_customuser"
    model = CustomUser
    form_class = CustomUserCreateForm
    template_name = "user/user_form.html"
    success_url = reverse_lazy("user:list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["page_title"] = "Add User"
        context["submit_label"] = "Create User"
        return context


class UserUpdateView(RequiredPermissionMixin, UpdateView):
    """Update an existing user."""

    required_permission = "user.change_customuser"
    model = CustomUser
    form_class = CustomUserForm
    template_name = "user/user_form.html"
    success_url = reverse_lazy("user:list")

    def get_queryset(self):
        return CustomUser.objects.filter(is_deleted=False)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["page_title"] = "Edit User"
        context["submit_label"] = "Save Changes"
        return context


class UserDeleteView(RequiredPermissionMixin, DeleteView):
    """Soft-delete a user (never hard delete)."""

    required_permission = "user.delete_customuser"
    model = CustomUser
    template_name = "user/user_confirm_delete.html"
    success_url = reverse_lazy("user:list")

    def get_queryset(self):
        return CustomUser.objects.filter(is_deleted=False)

    def form_valid(self, form):
        # Soft delete instead of hard delete
        self.object = self.get_object()
        self.object.soft_delete()
        return HttpResponseRedirect(self.success_url)