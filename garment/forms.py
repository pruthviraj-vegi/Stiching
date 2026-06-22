"""
Forms for the garment app.
Django ModelForms for CRUD operations.
"""

from django import forms
from django.utils.html import strip_tags
from .models import GarmentType, MeasurementField, GarmentMeasurementField


class GarmentTypeForm(forms.ModelForm):
    """Form for creating and updating garment types."""

    class Meta:
        """Meta options for GarmentTypeForm."""

        model = GarmentType
        fields = ["name", "description"]
        widgets = {
            "name": forms.TextInput(
                attrs={"class": "form-input", "placeholder": "e.g. Blouse, Lehenga, Dress"}
            ),
            "description": forms.Textarea(
                attrs={
                    "class": "form-textarea",
                    "placeholder": "Brief description of this garment type",
                    "rows": 3,
                }
            ),
        }

    def clean_name(self):
        """Strip HTML tags from garment type name."""
        name = self.cleaned_data.get("name", "")
        return strip_tags(name) if name else name

    def clean_description(self):
        """Strip HTML tags from garment type description."""
        description = self.cleaned_data.get("description", "")
        return strip_tags(description) if description else description


class MeasurementFieldForm(forms.ModelForm):
    """Form for creating and updating measurement fields."""

    class Meta:
        """Meta options for MeasurementFieldForm."""

        model = MeasurementField
        fields = ["name", "display_label", "description", "image"]
        widgets = {
            "name": forms.TextInput(
                attrs={"class": "form-input", "placeholder": "e.g. sleeve_length, bust, waist"}
            ),
            "display_label": forms.TextInput(
                attrs={"class": "form-input", "placeholder": "e.g. Sleeve Length, Bust, Waist"}
            ),
            "description": forms.Textarea(
                attrs={
                    "class": "form-textarea",
                    "placeholder": "Measurement hint for the tailor",
                    "rows": 3,
                }
            ),
            "image": forms.ClearableFileInput(
                attrs={"class": "form-input", "accept": "image/*"}
            ),
        }

    def clean_name(self):
        """Strip HTML tags from measurement field name (internal key)."""
        name = self.cleaned_data.get("name", "")
        return strip_tags(name) if name else name

    def clean_display_label(self):
        """Strip HTML tags from measurement display label."""
        label = self.cleaned_data.get("display_label", "")
        return strip_tags(label) if label else label

    def clean_description(self):
        """Strip HTML tags from measurement field description."""
        description = self.cleaned_data.get("description", "")
        return strip_tags(description) if description else description


class GarmentMeasurementFieldForm(forms.ModelForm):
    """Form for linking measurement fields to garment types."""

    class Meta:
        """Meta options for GarmentMeasurementFieldForm."""

        model = GarmentMeasurementField
        fields = ["garment_type", "field", "display_order"]
        widgets = {
            "garment_type": forms.Select(attrs={"class": "form-select"}),
            "field": forms.Select(attrs={"class": "form-select"}),
            "display_order": forms.NumberInput(
                attrs={"class": "form-input", "placeholder": "0", "min": "0"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["garment_type"].queryset = GarmentType.objects.filter(is_deleted=False)
        self.fields["field"].queryset = MeasurementField.objects.filter(is_deleted=False)


class BulkLinkMeasurementFieldsForm(forms.Form):
    """
    Checkbox form to bulk-link existing measurement fields to a garment type.
    Shows only fields NOT already linked to the garment type.
    """

    fields_to_link = forms.ModelMultipleChoiceField(
        queryset=MeasurementField.objects.none(),
        widget=forms.CheckboxSelectMultiple(attrs={"class": "checkbox-input"}),
        required=True,
        label="Select Measurement Fields",
    )

    def __init__(self, *args, garment_type=None, **kwargs):
        super().__init__(*args, **kwargs)
        if garment_type:
            # Exclude already-linked fields
            already_linked_ids = (
                GarmentMeasurementField.objects
                .filter(garment_type=garment_type, is_deleted=False)
                .values_list("field_id", flat=True)
            )
            self.fields["fields_to_link"].queryset = (
                MeasurementField.objects
                .filter(is_deleted=False)
                .exclude(id__in=already_linked_ids)
                .order_by("display_label")
            )


class QuickMeasurementFieldForm(forms.ModelForm):
    """
    Inline form to create a new measurement field and auto-link it
    to the current garment type.
    """

    class Meta:
        """Meta options for QuickMeasurementFieldForm."""

        model = MeasurementField
        fields = ["name", "display_label", "description", "image"]
        widgets = {
            "name": forms.TextInput(
                attrs={"class": "form-input", "placeholder": "e.g. sleeve_length"}
            ),
            "display_label": forms.TextInput(
                attrs={"class": "form-input", "placeholder": "e.g. Sleeve Length"}
            ),
            "description": forms.Textarea(
                attrs={
                    "class": "form-textarea",
                    "placeholder": "How to take this measurement",
                    "rows": 2,
                }
            ),
            "image": forms.ClearableFileInput(
                attrs={"class": "form-input", "accept": "image/*"}
            ),
        }

    def clean_name(self):
        """Strip HTML tags from measurement field name (internal key)."""
        name = self.cleaned_data.get("name", "")
        return strip_tags(name) if name else name

    def clean_display_label(self):
        """Strip HTML tags from measurement display label."""
        label = self.cleaned_data.get("display_label", "")
        return strip_tags(label) if label else label

    def clean_description(self):
        """Strip HTML tags from measurement field description."""
        description = self.cleaned_data.get("description", "")
        return strip_tags(description) if description else description
