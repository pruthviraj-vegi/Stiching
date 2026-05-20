"""
Custom user manager for the user app.

Imported fields from:
- django.contrib.auth.models import BaseUserManager
- django.utils.translation import gettext_lazy as _
- base.manager import SoftDeleteManager
"""

from django.contrib.auth.models import BaseUserManager
from django.utils.translation import gettext_lazy as _

from base.manager import SoftDeleteManager


class CustomUserManager(SoftDeleteManager, BaseUserManager):
    """Manager for CustomUser model, providing custom user creation methods."""

    def create_user(
        self,
        first_name,
        phone_number,
        password,
        last_name=None,
        **extra_fields
    ):
        """Create and save a regular User with the given details."""
        if not first_name:
            raise ValueError(_("Users must submit a first name"))
        if not phone_number:
            raise ValueError(_("Users must submit a phone number"))


        user = self.model(
            first_name=first_name,
            last_name=last_name or "",
            phone_number=phone_number,
            **extra_fields
        )
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(
        self,
        first_name,
        phone_number,
        password,
        last_name=None,
        **extra_fields
    ):
        """Create and save a SuperUser with the given details."""
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError(_("Superusers must have is_staff=True"))
        if extra_fields.get("is_superuser") is not True:
            raise ValueError(_("Superusers must have is_superuser=True"))

        return self.create_user(
            first_name=first_name,
            phone_number=phone_number,
            password=password,
            last_name=last_name,
            **extra_fields
        )
