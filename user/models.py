# Create your models here.
"""
Imported fields from:
- django.db import models
- django.conf import settings
- django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
- django.utils.translation import gettext_lazy as _
- base.manager import SoftDeleteModel
- base.utility import StringProcessor
- .managers import CustomUserManager
"""

from django.db import models

from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
from django.utils.translation import gettext_lazy as _

from base.manager import SoftDeleteModel
from base.utility import StringProcessor

from .managers import CustomUserManager

User = settings.AUTH_USER_MODEL


class CustomUser(AbstractBaseUser, PermissionsMixin, SoftDeleteModel):
    """Custom User model for the application."""

    first_name = models.CharField(max_length=255, null=True, blank=True)
    last_name = models.CharField(max_length=255, null=True, blank=True)

    profile_id = models.CharField(max_length=255, unique=True, null=True, blank=True)

    phone_number = models.CharField(
        max_length=15, unique=True, verbose_name=_("Phone Number")
    )

    address = models.TextField(max_length=255, null=True, blank=True)

    is_staff = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    date_joined = models.DateTimeField(auto_now_add=True)

    class Meta:
        """Meta options and DB indexes for CustomUser."""

        indexes = [
            models.Index(fields=["is_deleted"]),
            models.Index(fields=["date_joined"]),
        ]

    # --- ADDED TO FIX MIGRATION ERROR ---
    # These fields are required to avoid clashes with the default User model's
    # reverse accessors when you have a custom user model.
    groups = models.ManyToManyField(
        "auth.Group",
        verbose_name=_("groups"),
        blank=True,
        help_text=_(
            "The groups this user belongs to. A user will get all permissions "
            "granted to each of their groups."
        ),
        related_name="customuser_set",  # Unique related_name
        related_query_name="user",
    )
    user_permissions = models.ManyToManyField(
        "auth.Permission",
        verbose_name=_("user permissions"),
        blank=True,
        help_text=_("Specific permissions for this user."),
        related_name="customuser_permissions_set",  # Unique related_name
        related_query_name="user",
    )

    USERNAME_FIELD = "phone_number"
    REQUIRED_FIELDS = ["first_name"]
    objects = CustomUserManager()

    def save(self, *args, **kwargs):
        """Normalise name fields, generate profile_id, and save the user."""

        self.first_name = StringProcessor(self.first_name).toTitle()
        self.last_name = StringProcessor(self.last_name).toTitle()
        self.address = StringProcessor(self.address).toTitle()

        # Save first to get pk if it doesn't exist (for new instances)
        is_new = self.pk is None
        if is_new:
            super().save(*args, **kwargs)

        # Generate profile_id with pk
        if not self.profile_id:
            self.profile_id = StringProcessor(f"PerfectFit@{self.pk}").toUppercase()
        else:
            self.profile_id = StringProcessor(self.profile_id).toUppercase()

        # Save again if this was a new instance to update profile_id, otherwise just save
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.first_name} {self.last_name} ({self.phone_number})"

    @property
    def username(self):
        """Return the username of the user (first name)."""
        return self.first_name

    def get_full_name(self):
        """Return the first_name plus the last_name, with a space in between."""
        parts = [self.first_name, self.last_name]
        full_name = " ".join([str(p) for p in parts if p])
        return full_name.strip()

    def get_short_name(self):
        """Return the short name for the user."""
        return self.first_name or ""

    @property
    def full_name(self):
        """Return the full name of the user."""
        return self.get_full_name()
