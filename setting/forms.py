"""
Forms for the setting app.
"""

from django import forms
from django.utils.html import strip_tags
from base.forms import sanitize_phone_number
from .models import Shop


class ShopForm(forms.ModelForm):
    """Form for creating and updating shop settings."""

    class Meta:
        """Meta options for ShopForm."""

        model = Shop
        fields = [
            "name",
            "description",
            "address",
            "city",
            "pincode",
            "phone_number",
            "email",
            "printer_ip",
            "printer_port",
            "printer_timeout",
        ]
        widgets = {
            "name": forms.TextInput(
                attrs={"class": "form-input", "placeholder": "Shop name"}
            ),
            "description": forms.Textarea(
                attrs={
                    "class": "form-textarea",
                    "placeholder": "A short description of your shop",
                    "rows": 3,
                }
            ),
            "address": forms.Textarea(
                attrs={
                    "class": "form-textarea",
                    "placeholder": "Street address or building details",
                    "rows": 3,
                }
            ),
            "city": forms.TextInput(
                attrs={"class": "form-input", "placeholder": "City"}
            ),
            "pincode": forms.TextInput(
                attrs={
                    "class": "form-input",
                    "placeholder": "Pincode",
                }
            ),
            "phone_number": forms.TextInput(
                attrs={
                    "class": "form-input",
                    "placeholder": "Phone number",
                    "type": "tel",
                }
            ),
            "email": forms.EmailInput(
                attrs={"class": "form-input", "placeholder": "email@example.com"}
            ),
            "printer_ip": forms.TextInput(
                attrs={
                    "class": "form-input",
                    "placeholder": "e.g., 192.168.1.50",
                }
            ),
            "printer_port": forms.NumberInput(
                attrs={
                    "class": "form-input",
                    "placeholder": "9100",
                }
            ),
            "printer_timeout": forms.NumberInput(
                attrs={
                    "class": "form-input",
                    "placeholder": "10",
                }
            ),
        }

    def clean_name(self):
        """Strip HTML tags from shop name."""
        name = self.cleaned_data.get("name", "")
        return strip_tags(name) if name else name

    def clean_description(self):
        """Strip HTML tags from shop description."""
        description = self.cleaned_data.get("description", "")
        return strip_tags(description) if description else description

    def clean_address(self):
        """Strip HTML tags from shop address."""
        address = self.cleaned_data.get("address", "")
        return strip_tags(address) if address else address

    def clean_city(self):
        """Strip HTML tags from city field."""
        city = self.cleaned_data.get("city", "")
        return strip_tags(city) if city else city

    def clean_phone_number(self):
        """Sanitize phone number to digits only."""
        phone = self.cleaned_data.get("phone_number")
        if phone:
            return sanitize_phone_number(phone)
        return phone
