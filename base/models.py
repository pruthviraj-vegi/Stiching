"""
Base app models.
Defines the Thumbnail model used for auto-generated WebP thumbnails.
"""

from django.db import models
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType


class Thumbnail(models.Model):
    """Generic auto-generated WebP thumbnail for any image-carrying model."""

    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveIntegerField()
    content_object = GenericForeignKey("content_type", "object_id")
    field_name = models.CharField(max_length=64)
    image = models.ImageField(upload_to="thumbnails/")
    source_name = models.CharField(
        max_length=255,
        blank=True,
        help_text="Original image file name — used to skip regeneration when unchanged.",
    )

    class Meta:
        """Meta options for the Thumbnail model."""

        unique_together = [("content_type", "object_id", "field_name")]
        indexes = [
            models.Index(fields=["content_type", "object_id", "field_name"]),
        ]

    def __str__(self):
        return f"Thumb for {self.content_type}.{self.field_name} #{self.object_id}"

    def save(self, *args, **kwargs):
        # Delete the old thumbnail file from disk when replaced.
        if self.pk:
            try:
                old = Thumbnail.objects.get(pk=self.pk)
                if old.image and old.image.name != self.image.name:
                    old.image.delete(save=False)
            except Thumbnail.DoesNotExist:
                pass
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        # Clean up the file from disk.
        if self.image:
            self.image.delete(save=False)
        super().delete(*args, **kwargs)
