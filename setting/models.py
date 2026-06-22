"""
Models for the setting app.
Contains the Shop model for boutique business configuration.
"""

from django.db import models
from base.manager import SoftDeleteModel
from base.utility import StringProcessor


class Shop(SoftDeleteModel):
    """Model representing a retail shop or business location."""
    # --- 1. Basic Information ---
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True, help_text="A short description of the shop")

    # --- 2. Location Details ---
    address = models.TextField(help_text="Street address or building details")
    city = models.CharField(max_length=100)

    # We use CharField for Pincode instead of IntegerField so it doesn't accidentally
    # delete leading zeros (e.g., if a pin code starts with '0')
    pincode = models.CharField(max_length=10)

    # --- 3. Network & Printer Details ---
    printer_ip = models.GenericIPAddressField(
        blank=True,
        null=True,
        help_text="e.g., 192.168.1.50",
    )

    # PositiveIntegerField ensures no negative numbers.
    # 9100 is the standard default port for most network receipt printers!
    printer_port = models.PositiveIntegerField(
        default=9100,
        blank=True,
        null=True,
        help_text="Usually 9100 for raw network printing",
    )
    printer_timeout = models.PositiveIntegerField(
        default=10,
        blank=True,
        null=True,
        help_text="Connection timeout in seconds",
    )

    # --- 4. Contact Information ---
    phone_number = models.CharField(max_length=20, blank=True)
    email = models.EmailField(blank=True)


    # --- 6. Timestamps ---
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.name} - {self.city}"


    def save(self, *args, **kwargs):
        """Normalise name, description, and address to title-case before saving."""
        self.name = StringProcessor(self.name).toTitle()
        self.description = StringProcessor(self.description).toTitle()
        self.address = StringProcessor(self.address).toTitle()
        super().save(*args, **kwargs)
