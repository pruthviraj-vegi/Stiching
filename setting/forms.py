"""
Forms for the setting app.
"""

from django import forms
from .models import Shop


class ShopForm(forms.ModelForm):
    """Form for creating and updating shop settings."""

    class Meta:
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
