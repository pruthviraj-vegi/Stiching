"""
Authentication and user management forms.
"""

import re
from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth import authenticate


def sanitize_phone_number(phone):
    """
    Sanitize phone number by removing non-digit characters.
    Handles Indian phone numbers (10 digits) with optional +91 prefix.
    """
    if not phone:
        return phone

    # Remove all non-digit characters
    digits_only = re.sub(r'\D', '', phone)

    # Handle Indian numbers: remove leading 91 if present
    if digits_only.startswith('91') and len(digits_only) > 10:
        digits_only = digits_only[2:]

    # Ensure we have at least 10 digits
    if len(digits_only) < 10:
        raise forms.ValidationError(
            "Please enter a valid 10-digit phone number."
        )

    # Take only the last 10 digits
    return digits_only[-10:]


class CustomLoginForm(AuthenticationForm):
    """
    Custom login form that uses phone number instead of a username for authentication.
    """

    username = forms.CharField(
        max_length=15,
        widget=forms.TextInput(
            attrs={
                "class": "form-input",
                "placeholder": "Enter your phone number",
                "type": "tel",
            }
        ),
        label="Phone Number",
    )
    password = forms.CharField(
        widget=forms.PasswordInput(
            attrs={"class": "form-input", "placeholder": "Enter your password"}
        ),
        label="Password",
    )
    remember = forms.BooleanField(
        required=False,
        widget=forms.CheckboxInput(attrs={"class": "checkbox-input"}),
        label="Remember me",
    )

    def clean_username(self):
        """Sanitize the phone number input."""
        username = self.cleaned_data.get("username")
        if username:
            return sanitize_phone_number(username)
        return username

    def clean(self):
        # Get the phone number from the username field (which is actually phone_number)
        phone_number = self.cleaned_data.get("username")
        password = self.cleaned_data.get("password")

        if phone_number and password:
            # Try to authenticate with phone number
            user = authenticate(username=phone_number, password=password)
            if user is None:
                raise forms.ValidationError(
                    "Invalid phone number or password. Please try again."
                )
            if user.is_deleted:
                raise forms.ValidationError(
                    "This account has been deactivated. Please contact administrator."
                )
            self.user_cache = user
        return self.cleaned_data
