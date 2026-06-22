"""
Measurement app models.

Stores actual measurement data for customers.
- CustomerMeasurement: A saved measurement profile (e.g. "My blouse — 2024")
- MeasurementValue: The numeric values for each field (added after confirmation)
"""

from django.db import models

from base.manager import SoftDeleteModel
from base.utility import StringProcessor

from customer.models import Customer
from garment.models import GarmentType, MeasurementField


class CustomerMeasurement(SoftDeleteModel):
    """
    A saved measurement profile for a customer.
    One customer can have multiple profiles:
      e.g. "My blouse measurements", "My dress measurements"

    This is the BASE template. Piece-level tweaks live in PieceMeasurement.
    """

    customer     = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="measurements")
    garment_type = models.ForeignKey(GarmentType, on_delete=models.SET_NULL, null=True, related_name="customer_measurements")
    label        = models.CharField(max_length=150)          # e.g. "My blouse — 2024"
    notes        = models.TextField(blank=True)
    created_at   = models.DateTimeField(auto_now_add=True)
    updated_at   = models.DateTimeField(auto_now=True)

    class Meta:
        """Meta options and DB indexes for CustomerMeasurement."""

        indexes = [
            models.Index(fields=["is_deleted"]),
            models.Index(fields=["customer", "is_deleted"]),
            models.Index(fields=["garment_type", "is_deleted"]),
            models.Index(fields=["created_at"]),
        ]

    def __str__(self):
        return f"{self.customer.name} — {self.label}"

    def save(self, *args, **kwargs):
        self.label = StringProcessor(self.label).toTitle()
        self.notes = StringProcessor(self.notes).toTitle()
        super().save(*args, **kwargs)


class MeasurementValue(models.Model):
    """
    Stores the actual numeric value for each measurement field.
    Linked to a CustomerMeasurement profile.

    This is the engine of the dynamic measurement system:
      - UI queries GarmentMeasurementField to know which fields to show
      - Each filled value is saved as one row here
    """

    customer_measurement = models.ForeignKey(
        CustomerMeasurement,
        on_delete=models.CASCADE,
        related_name="values",
    )
    field  = models.ForeignKey(MeasurementField, on_delete=models.CASCADE)
    value  = models.DecimalField(max_digits=6, decimal_places=2)

    class Meta:
        """Meta options and DB indexes for MeasurementValue."""

        constraints = [
            models.UniqueConstraint(
                fields=["customer_measurement", "field"],
                name="unique_field_per_customer_measurement",
            ),
        ]
        indexes = [
            models.Index(fields=["customer_measurement"]),
            models.Index(fields=["field"]),
        ]

    def __str__(self):
        return f"{self.field.display_label}: {self.value}"
