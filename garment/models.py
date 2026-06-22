"""
Imported fields from:
- django.db import models
- django.conf import settings
- base.utility import StringProcessor
- base.manager import SoftDeleteModel
"""
from django.db import models
from django.conf import settings
from django.core.validators import FileExtensionValidator

from base.utility import StringProcessor
from base.manager import SoftDeleteModel, validate_file_size
from base.thumbnail import get_thumbnail_url, register_image_model

User = settings.AUTH_USER_MODEL

# Create your models here.

class GarmentType(SoftDeleteModel):
    """
    Master list of garment types: Blouse, Dress, Lehenga, etc.
    Adding a new garment tomorrow = insert one row here + link fields.
    Zero code change needed.
    """

    name        = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    created_at  = models.DateTimeField(auto_now_add=True)

    class Meta:
        """Meta options and DB indexes for GarmentType."""

        indexes = [
            models.Index(fields=["is_deleted"]),
            models.Index(fields=["created_at"]),
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        """Normalise name and description to title-case before saving."""
        self.name = StringProcessor(self.name).toTitle()
        self.description = StringProcessor(self.description).toTitle()
        super().save(*args, **kwargs)


class MeasurementField(SoftDeleteModel):
    """
    All possible measurement fields that any garment might need.
    e.g. bust, waist, hip, sleeve_length, neck_depth, back_length ...

    Adding a new field (e.g. 'ankle_length') tomorrow:
      - Insert one row here
      - Link it to whichever GarmentType needs it
      - Done. No schema change.
    """

    name          = models.CharField(max_length=100, unique=True)   # internal key e.g. 'sleeve_length'
    display_label = models.CharField(max_length=150)                # shown in UI e.g. 'Sleeve Length'
    description   = models.TextField(blank=True)                    # hints for the tailor
    image         = models.ImageField(
        upload_to="measurements/",
        blank=True,
        null=True,
        verbose_name="Reference Image",
        validators=[FileExtensionValidator(["jpg", "jpeg", "png", "webp", "gif"]), validate_file_size],
    )
    created_at    = models.DateTimeField(auto_now_add=True)

    class Meta:
        """Meta options and DB indexes for MeasurementField."""

        indexes = [
            models.Index(fields=["is_deleted"]),
            models.Index(fields=["display_label"]),
            models.Index(fields=["created_at"]),
        ]

    def __str__(self):
        return self.display_label

    @property
    def thumbnail_url(self):
        """Return thumbnail URL for the measurement field image."""
        return get_thumbnail_url(self, "image")

    def save(self, *args, **kwargs):
        """Normalise name, display_label, and description before saving."""
        self.name = StringProcessor(self.name).toLowercase()
        self.display_label = StringProcessor(self.display_label).toTitle()
        self.description = StringProcessor(self.description).toTitle()
        super().save(*args, **kwargs)


class GarmentMeasurementField(SoftDeleteModel):
    """
    Controls which measurement fields appear for each garment type.
    
    This is a linking table that defines the measurement fields for each garment type.
    It allows you to customize the measurement fields for each garment type without 
    modifying the MeasurementField model.

    Blouse  → bust, waist, shoulder, sleeve_length, neck_depth, back_length, front_length
    Dress   → bust, waist, hip, full_length, sleeve_length, shoulder, neck_depth

    display_order : controls the order fields appear on the measurement form
    """

    garment_type  = models.ForeignKey(GarmentType, on_delete=models.CASCADE, related_name="measurement_fields")
    field         = models.ForeignKey(MeasurementField, on_delete=models.CASCADE, related_name="garment_links")
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        """
        - verbose_name: singular form for admin
        - verbose_name_plural: plural form for admin
        - unique_together: prevents duplicate entries
        - ordering: order in which fields appear on the measurement form
        """
        verbose_name = "Garment Measurement Field"
        verbose_name_plural = "Garment Measurement Fields"
        unique_together = ("garment_type", "field")
        ordering        = ["display_order"]
        indexes = [
            models.Index(fields=["is_deleted"]),
            models.Index(fields=["garment_type", "is_deleted", "display_order"]),
            models.Index(fields=["field", "is_deleted"]),
        ]

    def __str__(self):
        return f"{self.garment_type.name} - {self.field.name}"


register_image_model(MeasurementField)
