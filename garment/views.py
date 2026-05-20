"""
Views for the garment app.
Pure Django SSR with class-based views.
"""

from django.views.generic import ListView, CreateView, UpdateView, DeleteView, DetailView
from django.views import View
from django.urls import reverse_lazy, reverse
from django.http import HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404

from django.db.models import Count, Q

from base.decorators import RequiredPermissionMixin

from .models import GarmentType, MeasurementField, GarmentMeasurementField
from .forms import (
    GarmentTypeForm,
    MeasurementFieldForm,
    GarmentMeasurementFieldForm,
    BulkLinkMeasurementFieldsForm,
    QuickMeasurementFieldForm,
)


# ─────────────────────────────────────────────
# GARMENT TYPE VIEWS
# ─────────────────────────────────────────────

class GarmentTypeListView(RequiredPermissionMixin, ListView):
    """List all active (non-deleted) garment types."""

    required_permission = "garment.view_garmenttype"
    model = GarmentType
    template_name = "garment/garment_type/garmenttype_list.html"
    context_object_name = "garment_types"

    def get_queryset(self):
        qs = GarmentType.objects.filter(is_deleted=False).order_by("name")
        # Annotate with linked field count
        return qs.annotate(
            field_count=Count(
                "measurement_fields",
                filter=Q(measurement_fields__is_deleted=False),
            )
        )


class GarmentTypeCreateView(RequiredPermissionMixin, CreateView):
    """Create a new garment type."""

    required_permission = "garment.add_garmenttype"
    model = GarmentType
    form_class = GarmentTypeForm
    template_name = "garment/garment_type/garmenttype_form.html"
    success_url = reverse_lazy("garment:list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["page_title"] = "Add Garment Type"
        context["submit_label"] = "Create Garment Type"
        return context


class GarmentTypeUpdateView(RequiredPermissionMixin, UpdateView):
    """Update an existing garment type."""

    required_permission = "garment.change_garmenttype"
    model = GarmentType
    form_class = GarmentTypeForm
    template_name = "garment/garment_type/garmenttype_form.html"
    success_url = reverse_lazy("garment:list")

    def get_queryset(self):
        return GarmentType.objects.filter(is_deleted=False)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["page_title"] = "Edit Garment Type"
        context["submit_label"] = "Save Changes"
        return context


class GarmentTypeDeleteView(RequiredPermissionMixin, DeleteView):
    """Soft-delete a garment type (never hard delete)."""

    required_permission = "garment.delete_garmenttype"
    model = GarmentType
    template_name = "garment/garment_type/garmenttype_confirm_delete.html"
    success_url = reverse_lazy("garment:list")

    def get_queryset(self):
        return GarmentType.objects.filter(is_deleted=False)

    def form_valid(self, form):
        self.object = self.get_object()
        self.object.soft_delete()
        return HttpResponseRedirect(self.success_url)


# ─────────────────────────────────────────────
# GARMENT TYPE DETAIL — Manage Measurement Fields
# ─────────────────────────────────────────────

class GarmentTypeDetailView(RequiredPermissionMixin, DetailView):
    """
    Detail page for a garment type.
    Shows all linked measurement fields and provides:
      - Bulk-link existing fields via checkboxes
      - Quick-create a new field and auto-link it
      - Unlink individual fields
    """

    required_permission = "garment.view_garmenttype"
    model = GarmentType
    template_name = "garment/garment_type/garmenttype_detail.html"
    context_object_name = "garment"

    def get_queryset(self):
        return GarmentType.objects.filter(is_deleted=False)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        garment = self.object

        # Linked measurement fields (ordered)
        context["linked_fields"] = (
            GarmentMeasurementField.objects
            .filter(garment_type=garment, is_deleted=False)
            .select_related("field")
            .order_by("display_order")
        )

        # Bulk link form (shows unlinked fields)
        context["bulk_link_form"] = BulkLinkMeasurementFieldsForm(garment_type=garment)

        # Quick create form
        context["quick_create_form"] = QuickMeasurementFieldForm()

        return context


class GarmentTypeBulkLinkView(RequiredPermissionMixin, View):
    """Handle bulk-linking existing measurement fields to a garment type."""

    required_permission = "garment.add_garmentmeasurementfield"

    def post(self, request, pk):
        """"
        Handle bulk-linking existing measurement fields to a garment type.
        """
        garment = get_object_or_404(GarmentType, pk=pk, is_deleted=False)
        form = BulkLinkMeasurementFieldsForm(request.POST, garment_type=garment)
        is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"

        if form.is_valid():
            fields_to_link = form.cleaned_data["fields_to_link"]
            max_order = (
                GarmentMeasurementField.objects
                .filter(garment_type=garment, is_deleted=False)
                .order_by("-display_order")
                .values_list("display_order", flat=True)
                .first()
            ) or 0

            created_links = []
            for i, field in enumerate(fields_to_link, start=1):
                # Check if a soft-deleted link already exists — restore it instead of creating
                existing = GarmentMeasurementField.all_objects.filter(
                    garment_type=garment, field=field
                ).first()
                if existing:
                    existing.is_deleted = False
                    existing.display_order = max_order + i
                    existing.save(update_fields=["is_deleted", "display_order"])
                    link = existing
                else:
                    link = GarmentMeasurementField.objects.create(
                        garment_type=garment,
                        field=field,
                        display_order=max_order + i,
                    )
                created_links.append({
                    "link_pk": link.pk,
                    "field_pk": field.pk,
                    "display_label": field.display_label,
                    "name": field.name,
                    "description": (field.description or "")[:60],
                    "image_url": field.image.url if field.image else "",
                    "display_order": link.display_order,
                })

            if is_ajax:
                return JsonResponse({"ok": True, "linked": created_links})

        elif is_ajax:
            return JsonResponse({"ok": False, "errors": form.errors}, status=400)

        return HttpResponseRedirect(reverse("garment:detail", args=[pk]))


class GarmentTypeQuickCreateFieldView(RequiredPermissionMixin, View):
    """Create a new measurement field and auto-link it to this garment type."""

    required_permission = "garment.add_measurementfield"

    def post(self, request, pk):
        """
        Handle quick-creating a new measurement field and auto-linking it to this garment type.
        """
        garment = get_object_or_404(GarmentType, pk=pk, is_deleted=False)
        form = QuickMeasurementFieldForm(request.POST, request.FILES)
        is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"

        if form.is_valid():
            new_field = form.save()

            max_order = (
                GarmentMeasurementField.objects
                .filter(garment_type=garment, is_deleted=False)
                .order_by("-display_order")
                .values_list("display_order", flat=True)
                .first()
            ) or 0

            link = GarmentMeasurementField.objects.create(
                garment_type=garment,
                field=new_field,
                display_order=max_order + 1,
            )

            if is_ajax:
                return JsonResponse({
                    "ok": True,
                    "linked": [{
                        "link_pk": link.pk,
                        "field_pk": new_field.pk,
                        "display_label": new_field.display_label,
                        "name": new_field.name,
                        "description": (new_field.description or "")[:60],
                        "image_url": new_field.image.url if new_field.image else "",
                        "display_order": link.display_order,
                    }],
                })

        elif is_ajax:
            return JsonResponse({"ok": False, "errors": form.errors}, status=400)

        return HttpResponseRedirect(reverse("garment:detail", args=[pk]))


class GarmentTypeUnlinkFieldView(RequiredPermissionMixin, View):
    """Unlink (soft-delete) a measurement field from a garment type."""

    required_permission = "garment.delete_garmentmeasurementfield"

    def post(self, request, pk, link_pk):
        """
        Unlink (soft-delete) a measurement field from a garment type.
        """
        link = get_object_or_404(
            GarmentMeasurementField,
            pk=link_pk,
            garment_type_id=pk,
            is_deleted=False,
        )
        field_pk = link.field_id
        field_label = link.field.display_label
        link.soft_delete()

        is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
        if is_ajax:
            return JsonResponse({
                "ok": True,
                "unlinked_pk": link_pk,
                "field_pk": field_pk,
                "field_label": field_label,
            })

        return HttpResponseRedirect(reverse("garment:detail", args=[pk]))


# ─────────────────────────────────────────────
# MEASUREMENT FIELD VIEWS
# ─────────────────────────────────────────────

class MeasurementFieldListView(RequiredPermissionMixin, ListView):
    """List all active (non-deleted) measurement fields."""

    required_permission = "garment.view_measurementfield"
    model = MeasurementField
    template_name = "garment/measurement_field/measurementfield_list.html"
    context_object_name = "measurement_fields"

    def get_queryset(self):
        return MeasurementField.objects.filter(is_deleted=False).order_by("display_label")


class MeasurementFieldCreateView(RequiredPermissionMixin, CreateView):
    """Create a new measurement field."""

    required_permission = "garment.add_measurementfield"
    model = MeasurementField
    form_class = MeasurementFieldForm
    template_name = "garment/measurement_field/measurementfield_form.html"
    success_url = reverse_lazy("garment:measurement_list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["page_title"] = "Add Measurement Field"
        context["submit_label"] = "Create Field"
        return context


class MeasurementFieldUpdateView(RequiredPermissionMixin, UpdateView):
    """Update an existing measurement field."""

    required_permission = "garment.change_measurementfield"
    model = MeasurementField
    form_class = MeasurementFieldForm
    template_name = "garment/measurement_field/measurementfield_form.html"
    success_url = reverse_lazy("garment:measurement_list")

    def get_queryset(self):
        return MeasurementField.objects.filter(is_deleted=False)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["page_title"] = "Edit Measurement Field"
        context["submit_label"] = "Save Changes"
        return context


class MeasurementFieldDeleteView(RequiredPermissionMixin, DeleteView):
    """Soft-delete a measurement field (never hard delete)."""

    required_permission = "garment.delete_measurementfield"
    model = MeasurementField
    template_name = "garment/measurement_field/measurementfield_confirm_delete.html"
    success_url = reverse_lazy("garment:measurement_list")

    def get_queryset(self):
        return MeasurementField.objects.filter(is_deleted=False)

    def form_valid(self, form):
        self.object = self.get_object()
        self.object.soft_delete()
        return HttpResponseRedirect(self.success_url)


# ─────────────────────────────────────────────
# GARMENT MEASUREMENT FIELD (LINK) VIEWS
# ─────────────────────────────────────────────

class GarmentMeasurementFieldListView(RequiredPermissionMixin, ListView):
    """List all garment-to-measurement-field links."""

    required_permission = "garment.view_garmentmeasurementfield"
    model = GarmentMeasurementField
    template_name = "garment/measurement_link/garmentmeasurementfield_list.html"
    context_object_name = "links"

    def get_queryset(self):
        return (
            GarmentMeasurementField.objects.filter(is_deleted=False)
            .select_related("garment_type", "field")
            .order_by("garment_type__name", "display_order")
        )


class GarmentMeasurementFieldCreateView(RequiredPermissionMixin, CreateView):
    """Link a measurement field to a garment type."""

    required_permission = "garment.add_garmentmeasurementfield"
    model = GarmentMeasurementField
    form_class = GarmentMeasurementFieldForm
    template_name = "garment/measurement_link/garmentmeasurementfield_form.html"
    success_url = reverse_lazy("garment:link_list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["page_title"] = "Link Measurement Field"
        context["submit_label"] = "Create Link"
        return context


class GarmentMeasurementFieldUpdateView(RequiredPermissionMixin, UpdateView):
    """Update a garment-to-measurement-field link."""

    required_permission = "garment.change_garmentmeasurementfield"
    model = GarmentMeasurementField
    form_class = GarmentMeasurementFieldForm
    template_name = "garment/measurement_link/garmentmeasurementfield_form.html"
    success_url = reverse_lazy("garment:link_list")

    def get_queryset(self):
        return GarmentMeasurementField.objects.filter(is_deleted=False)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["page_title"] = "Edit Link"
        context["submit_label"] = "Save Changes"
        return context


class GarmentMeasurementFieldDeleteView(RequiredPermissionMixin, DeleteView):
    """Soft-delete a garment-to-measurement-field link."""

    required_permission = "garment.delete_garmentmeasurementfield"
    model = GarmentMeasurementField
    template_name = "garment/measurement_link/garmentmeasurementfield_confirm_delete.html"
    success_url = reverse_lazy("garment:link_list")

    def get_queryset(self):
        return GarmentMeasurementField.objects.filter(is_deleted=False)

    def form_valid(self, form):
        self.object = self.get_object()
        self.object.soft_delete()
        return HttpResponseRedirect(self.success_url)
