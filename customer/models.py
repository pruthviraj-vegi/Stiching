"""
Imported fields from:
- django.db import models
- django.conf import settings
- django.utils.translation import gettext_lazy as _
- base.utility import StringProcessor
- base.manager import SoftDeleteModel
"""

from django.db import models
from django.conf import settings
from django.utils.translation import gettext_lazy as _
from django.core.validators import FileExtensionValidator

from base.utility import StringProcessor
from base.manager import SoftDeleteModel, validate_file_size
from base.thumbnail import get_thumbnail_url, register_image_model

User = settings.AUTH_USER_MODEL

# Create your models here.


class Customer(SoftDeleteModel):
    """
    Customer model for the application.

    Fields:
        name: Name of the customer.
        phone_number: Phone number of the customer.
        email: Email of the customer.
        gender: Gender of the customer.
        image: Photo of the customer.
        address: Address of the customer.
        notes: Notes about the customer.
    """

    class GenderChoice(models.TextChoices):
        """
        Gender choices for the customer model.
        Choices are:
            - Male
            - Female
        """
        MALE = "male", "Male"
        FEMALE = "female", "Female"

    name = models.CharField(max_length=150, verbose_name=_("Name"))
    phone_number = models.CharField(max_length=20, unique=True, verbose_name=_("Phone Number"))
    email = models.EmailField(blank=True, verbose_name=_("Email"))
    gender = models.CharField(
        max_length=10,
        choices=GenderChoice.choices,
        default=GenderChoice.FEMALE,
        verbose_name=_("Gender"),
    )
    image = models.ImageField(
        upload_to="customers/",
        blank=True,
        null=True,
        verbose_name=_("Photo"),
        validators=[FileExtensionValidator(["jpg", "jpeg", "png", "webp"]), validate_file_size],
    )
    address = models.TextField(blank=True, verbose_name=_("Address"))
    notes = models.TextField(blank=True, verbose_name=_("Notes"))

    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name="created_customers")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        """Meta options and DB indexes for the Customer model."""

        indexes = [
            models.Index(fields=["is_deleted"]),
            models.Index(fields=["created_by", "is_deleted"]),
            models.Index(fields=["created_at"]),
        ]

    def __str__(self):
        return f"{self.name} ({self.phone_number})"

    @property
    def thumbnail_url(self):
        """Return thumbnail URL for the customer profile image."""
        return get_thumbnail_url(self, "image")

    def save(self, *args, **kwargs):
        """Normalise name, address and notes to title-case before saving."""
        self.name = StringProcessor(self.name).toTitle()
        self.address = StringProcessor(self.address).toTitle()
        self.notes = StringProcessor(self.notes).toTitle()
        super().save(*args, **kwargs)


register_image_model(Customer)
