"""
Views for the measurement app.
Provides AJAX endpoints for dynamic measurement field loading, saving, and viewing.
"""

from decimal import Decimal, InvalidOperation
import re

from django.http import JsonResponse
from django.views import View
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.contrib import messages

from base.decorators import RequiredPermissionMixin

from garment.models import GarmentType, GarmentMeasurementField
from .models import CustomerMeasurement, MeasurementValue


class MeasurementFieldsForGarmentView(RequiredPermissionMixin, View):
    """
    AJAX: Return all measurement fields linked to a garment type.
    GET /measurements/api/fields/<garment_type_pk>/
    """

    required_permission = "garment.view_garmentmeasurementfield"

    def get(self, request, garment_type_pk):
        """Return all measurement fields linked to a garment type as JSON."""
        garment = get_object_or_404(GarmentType, pk=garment_type_pk, is_deleted=False)

        links = (
            GarmentMeasurementField.objects
            .filter(garment_type=garment, is_deleted=False)
            .select_related("field")
            .order_by("display_order")
        )

        fields = []
        for link in links:
            f = link.field
            fields.append({
                "field_pk": f.pk,
                "name": f.name,
                "display_label": f.display_label,
                "description": f.description or "",
                "image_url": f.image.url if f.image else "",
                "thumbnail_url": f.thumbnail_url if f.image else "",
                "display_order": link.display_order,
            })

        if not fields:
            info_message = f"No measurement fields linked to '{garment.name}' yet."
            messages.info(request, info_message)
            return JsonResponse(
                {"ok": True, "garment_name": garment.name, "fields": fields, "message": info_message}
            )

        return JsonResponse({"ok": True, "garment_name": garment.name, "fields": fields})


class SaveMeasurementsView(RequiredPermissionMixin, View):
    """
    AJAX: Save measurement values — creates a CustomerMeasurement profile
    and MeasurementValue rows, then returns the profile PK.

    POST /measurements/api/save/<customer_pk>/<garment_type_pk>/
    Body: field_<pk>=value pairs
    """

    required_permission = "measurement.add_customermeasurement"

    def post(self, request, customer_pk, garment_type_pk):
        """Save submitted measurement values and create a profile."""
        from customer.models import Customer

        customer = get_object_or_404(Customer, pk=customer_pk, is_deleted=False)
        garment = get_object_or_404(GarmentType, pk=garment_type_pk, is_deleted=False)

        # Collect and validate field values from POST data (field_<pk> = value)
        valid_values = {}
        field_key_re = re.compile(r"^field_(\d+)$")
        for key, val in request.POST.items():
            m = field_key_re.match(key)
            if not m:
                continue

            raw = val.strip()
            if not raw:
                continue

            try:
                field_pk = int(m.group(1))
            except ValueError:
                continue

            # Validate that the value is a real positive number
            try:
                numeric = Decimal(raw)
                if numeric <= 0:
                    continue
            except (InvalidOperation, ValueError):
                continue

            valid_values[field_pk] = numeric

        # ── Reject if nothing valid ──
        if not valid_values:
            error_message = "Please enter at least one measurement value (must be a positive number)."
            messages.error(request, error_message)
            return JsonResponse(
                {"ok": False, "error": error_message, "message": error_message},
                status=400,
            )

        # Create the measurement profile
        year = timezone.now().year
        label = f"{garment.name} — {year}"
        profile = CustomerMeasurement.objects.create(
            customer=customer,
            garment_type=garment,
            label=label,
        )

        # Save each validated value
        saved = []
        for field_pk, numeric in valid_values.items():
            mv = MeasurementValue.objects.create(
                customer_measurement=profile,
                field_id=field_pk,
                value=numeric,
            )
            saved.append({
                "field_pk": field_pk,
                "display_label": mv.field.display_label,
                "value": str(mv.value),
            })

        success_message = (
            f"Measurements saved for {customer.name} ({garment.name}) successfully."
        )
        messages.success(request, success_message)
        return JsonResponse({
            "ok": True,
            "profile_pk": profile.pk,
            "profile_label": profile.label,
            "values_saved": len(saved),
            "values": saved,
            "message": success_message,
        })


class ViewMeasurementProfileView(RequiredPermissionMixin, View):
    """
    AJAX: Return the saved measurement values for a CustomerMeasurement profile.
    GET /measurements/api/profile/<profile_pk>/
    """

    required_permission = "measurement.view_customermeasurement"

    def get(self, request, profile_pk):
        """Return saved measurement values for a profile as JSON."""
        profile = get_object_or_404(
            CustomerMeasurement, pk=profile_pk, is_deleted=False
        )

        values = (
            MeasurementValue.objects
            .filter(customer_measurement=profile)
            .select_related("field")
            .order_by("field__display_label")
        )

        fields = []
        for mv in values:
            fields.append({
                "field_pk": mv.field.pk,
                "display_label": mv.field.display_label,
                "value": str(mv.value),
                "description": mv.field.description or "",
                "image_url": mv.field.image.url if mv.field.image else "",
                "thumbnail_url": mv.field.thumbnail_url if mv.field.image else "",
            })

        if not fields:
            info_message = f"No measurement values found in profile '{profile.label}'."
            messages.info(request, info_message)
            return JsonResponse({
                "ok": True,
                "profile_pk": profile.pk,
                "profile_label": profile.label,
                "customer_name": profile.customer.name,
                "garment_type": profile.garment_type.name if profile.garment_type else "—",
                "created_at": profile.created_at.strftime("%d %b %Y, %I:%M %p"),
                "fields": fields,
                "message": info_message,
            })

        return JsonResponse({
            "ok": True,
            "profile_pk": profile.pk,
            "profile_label": profile.label,
            "customer_name": profile.customer.name,
            "garment_type": profile.garment_type.name if profile.garment_type else "—",
            "created_at": profile.created_at.strftime("%d %b %Y, %I:%M %p"),
            "fields": fields,
        })


class UpdateMeasurementsView(RequiredPermissionMixin, View):
    """
    AJAX: Update measurement values for an existing CustomerMeasurement profile.
    POST /measurements/api/update/<profile_pk>/
    Body: field_<pk>=value pairs
    """

    required_permission = "measurement.change_customermeasurement"

    def post(self, request, profile_pk):
        """Update measurement values for an existing profile."""
        profile = get_object_or_404(
            CustomerMeasurement, pk=profile_pk, is_deleted=False
        )

        # Collect and validate field values from POST data (field_<pk> = value)
        valid_values = {}
        field_key_re = re.compile(r"^field_(\d+)$")
        for key, val in request.POST.items():
            m = field_key_re.match(key)
            if not m:
                continue

            raw = val.strip()
            if not raw:
                continue

            try:
                field_pk = int(m.group(1))
            except ValueError:
                continue

            # Validate that the value is a real positive number
            try:
                numeric = Decimal(raw)
                if numeric <= 0:
                    continue
            except (InvalidOperation, ValueError):
                continue

            valid_values[field_pk] = numeric

        # Reject if nothing valid
        if not valid_values:
            error_message = "Please enter at least one measurement value (must be a positive number)."
            messages.error(request, error_message)
            return JsonResponse(
                {"ok": False, "error": error_message, "message": error_message},
                status=400,
            )

        # Update or create each value
        updated = []
        for field_pk, numeric in valid_values.items():
            mv, _created = MeasurementValue.objects.update_or_create(
                customer_measurement=profile,
                field_id=field_pk,
                defaults={"value": numeric},
            )
            updated.append({
                "field_pk": field_pk,
                "display_label": mv.field.display_label,
                "value": str(mv.value),
            })

        # Update the profile timestamp
        profile.save(update_fields=["updated_at"])

        success_message = (
            f"Measurements updated for {profile.customer.name} ({profile.label}) successfully."
        )
        messages.success(request, success_message)
        return JsonResponse({
            "ok": True,
            "profile_pk": profile.pk,
            "profile_label": profile.label,
            "values_updated": len(updated),
            "values": updated,
            "message": success_message,
        })
