"""Signal handlers for automatic thumbnail generation."""

import logging

from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.db.models.fields.files import ImageField

from base.thumbnail import IMAGE_MODEL_CONFIG, process_model_instance, delete_all_thumbnails

logger = logging.getLogger(__name__)


@receiver(post_save)
def thumbnail_post_save(sender, instance, created, raw, using, update_fields, **kwargs):
    """Generate thumbnails for registered image models after save."""
    if raw:
        return
    if type(instance) not in IMAGE_MODEL_CONFIG:
        return
    if update_fields is not None:
        img_field_names = {f.name for f in type(instance)._meta.get_fields() if isinstance(f, ImageField)}
        if not img_field_names.intersection(update_fields):
            return
    try:
        process_model_instance(instance)
    except Exception:
        logger.warning("Thumbnail generation failed for %s pk=%s", sender.__name__, instance.pk, exc_info=True)


@receiver(post_delete)
def thumbnail_post_delete(sender, instance, **kwargs):
    """Clean up thumbnails for registered image models after deletion."""
    if type(instance) not in IMAGE_MODEL_CONFIG:
        return
    try:
        delete_all_thumbnails(instance)
    except Exception:
        logger.warning("Thumbnail cleanup failed for %s pk=%s", sender.__name__, instance.pk, exc_info=True)
