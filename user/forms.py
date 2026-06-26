"""
Forms for the user app.
Django ModelForms for CRUD operations — no DRF serializers.
"""

from django import forms
from .models import CustomUser
from base.forms import sanitize_phone_number


class CustomUserForm(forms.ModelForm):
    """Form for creating and updating users."""

    password = forms.CharField(
        required=False,
        widget=forms.PasswordInput(
            attrs={
                "class": "form-input",
                "placeholder": "Enter password",
                "autocomplete": "new-password",
            }
        ),
        help_text="Leave blank to keep existing password (on update).",
    )

    # Role assignment via Django Groups (replaces boolean can_do_* flags)
    role_groups = forms.ModelMultipleChoiceField(
        queryset=None,  # set in __init__
        required=False,
        widget=forms.CheckboxSelectMultiple(attrs={"class": "checkbox-input"}),
        label="Roles",
    )

    class Meta:
        """Meta options for CustomUserForm."""

        model = CustomUser
        fields = [
            "first_name", "last_name", "phone_number", "address",
        ]
        widgets = {
            "first_name": forms.TextInput(
                attrs={"class": "form-input", "placeholder": "First name"}
            ),
            "last_name": forms.TextInput(
                attrs={"class": "form-input", "placeholder": "Last name"}
            ),
            "phone_number": forms.TextInput(
                attrs={
                    "class": "form-input",
                    "placeholder": "10-digit phone number",
                    "type": "tel",
                }
            ),
            "address": forms.Textarea(
                attrs={
                    "class": "form-textarea",
                    "placeholder": "Address",
                    "rows": 3,
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from django.contrib.auth.models import Group
        role_names = [
            "cutting_masters", "stitching_masters",
            "maggam_masters", "machine_masters", "service_workers",
        ]
        self.fields["role_groups"].queryset = Group.objects.filter(name__in=role_names)
        self.fields["role_groups"].label_from_instance = lambda obj: obj.name.replace("_", " ").title()
        # Pre-select current groups on edit
        if self.instance and self.instance.pk:
            self.fields["role_groups"].initial = self.instance.groups.filter(
                name__in=role_names
            )

    def clean_phone_number(self):
        """Sanitize phone number to digits only."""
        phone = self.cleaned_data.get("phone_number")
        if phone:
            return sanitize_phone_number(phone)
        return phone

    def save(self, commit=True):
        """Handle password hashing and group assignment on save."""
        user = super().save(commit=False)
        password = self.cleaned_data.get("password")
        if password:
            user.set_password(password)
        elif not user.pk:
            # New user without password — raise error
            raise forms.ValidationError("Password is required for new users.")
        if commit:
            user.save()
            # Sync role groups
            from django.contrib.auth.models import Group
            role_names = [
                "cutting_masters", "stitching_masters",
                "maggam_masters", "machine_masters", "service_workers",
            ]
            # Remove old role groups, keep non-role groups intact
            user.groups.remove(*Group.objects.filter(name__in=role_names))
            # Add selected role groups
            selected_groups = self.cleaned_data.get("role_groups", [])
            user.groups.add(*selected_groups)
        return user


class CustomUserCreateForm(CustomUserForm):
    """Form for creating new users — password is required."""

    password = forms.CharField(
        required=True,
        widget=forms.PasswordInput(
            attrs={
                "class": "form-input",
                "placeholder": "Set a password",
                "autocomplete": "new-password",
            }
        ),
    )
