"""
Forms for the customer app.
Django ModelForms for CRUD operations.
"""

from django import forms
from .models import Customer


class CustomerForm(forms.ModelForm):
    """Form for creating and updating customers."""

    class Meta:
        model = Customer
        fields = ["name", "phone_number", "email", "gender", "image", "address", "notes"]
        widgets = {
            "name": forms.TextInput(
                attrs={"class": "form-input", "placeholder": "Customer name"}
            ),
            "phone_number": forms.TextInput(
                attrs={
                    "class": "form-input",
                    "placeholder": "10-digit phone number",
                    "type": "tel",
                }
            ),
            "email": forms.EmailInput(
                attrs={"class": "form-input", "placeholder": "email@example.com"}
            ),
            "gender": forms.Select(attrs={"class": "form-select"}),
            "image": forms.ClearableFileInput(
                attrs={"class": "form-input", "accept": "image/*"}
            ),
            "address": forms.Textarea(
                attrs={
                    "class": "form-textarea",
                    "placeholder": "Address",
                    "rows": 3,
                }
            ),
            "notes": forms.Textarea(
                attrs={
                    "class": "form-textarea",
                    "placeholder": "Notes",
                    "rows": 3,
                }
            ),
        }