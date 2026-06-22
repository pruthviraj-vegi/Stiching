"""Thumbnail generation and management utilities."""

import logging
from collections import defaultdict
from io import BytesIO

from django.contrib.contenttypes.models import ContentType
from django.core.files.base import ContentFile

logger = logging.getLogger(__name__)

# {model_cls: {"max_dim": int, "quality": int}}
IMAGE_MODEL_CONFIG = {}


def register_image_model(model_cls, max_dim=300, quality=80):
    """Register a model for automatic thumbnail generation via signals.

    Args:
        model_cls: The Django model class.
        max_dim: Maximum thumbnail dimension (longest side). Default 300.
        quality: WebP quality (1-100). Default 80.
    """
    IMAGE_MODEL_CONFIG[model_cls] = {"max_dim": max_dim, "quality": quality}


# Backward-compatible alias used by signals.py
IMAGE_MODELS = IMAGE_MODEL_CONFIG


def generate_thumbnail_bytes(image_field_file, max_dim=300, quality=80):
    """Return a BytesIO buffer containing a WebP thumbnail.

    Opens the uploaded image with Pillow, converts to RGB, resizes
    so the largest dimension is max_dim (preserving aspect ratio),
    and saves as WebP at the given quality.

    Returns None if the image cannot be processed.
    """
    from PIL import Image

    try:
        img = Image.open(image_field_file)
        img = img.convert("RGB")
        try:
            resample_filter = Image.Resampling.LANCZOS
        except AttributeError:
            resample_filter = getattr(Image, "LANCZOS", getattr(Image, "ANTIALIAS", 1))
        img.thumbnail((max_dim, max_dim), resample_filter)
        buffer = BytesIO()
        img.save(buffer, format="WEBP", quality=quality)
        buffer.seek(0)
        return buffer
    except Exception:  # pylint: disable=broad-exception-caught
        logger.warning("Failed to generate thumbnail", exc_info=True)
        return None


def save_thumbnail(instance, field_name, image_field_file, max_dim=300, quality=80):
    """Generate and persist a Thumbnail for the given model instance + field.

    Skips regeneration if the source image file name hasn't changed.
    Uses update_or_create so re-saving with a new image replaces the old
    thumbnail atomically.
    """
    from base.models import Thumbnail

    source_name = image_field_file.name or ""
    content_type = ContentType.objects.get_for_model(instance)

    # Check if thumbnail already exists with the same source — skip if so.
    existing = Thumbnail.objects.filter(
        content_type=content_type,
        object_id=instance.pk,
        field_name=field_name,
    ).first()

    if existing and existing.source_name == source_name and existing.image:
        return existing  # Source unchanged — nothing to do.

    buffer = generate_thumbnail_bytes(image_field_file, max_dim=max_dim, quality=quality)
    if buffer is None:
        return None

    # Build a descriptive filename: thumb_orderitem_42_cloth_image.webp
    model_name = type(instance).__name__.lower()
    thumb_filename = f"thumb_{model_name}_{instance.pk}_{field_name}.webp"

    thumb, _created = Thumbnail.objects.update_or_create(
        content_type=content_type,
        object_id=instance.pk,
        field_name=field_name,
        defaults={
            "image": ContentFile(buffer.read(), name=thumb_filename),
            "source_name": source_name,
        },
    )
    return thumb


def delete_thumbnail(instance, field_name):
    """Delete the thumbnail for a specific model instance + field."""
    from base.models import Thumbnail

    try:
        content_type = ContentType.objects.get_for_model(instance)
        Thumbnail.objects.filter(
            content_type=content_type,
            object_id=instance.pk,
            field_name=field_name,
        ).delete()
    except Exception:  # pylint: disable=broad-exception-caught
        logger.warning("Failed to delete thumbnail", exc_info=True)


def delete_all_thumbnails(instance):
    """Delete all thumbnails for a given model instance."""
    from base.models import Thumbnail

    try:
        content_type = ContentType.objects.get_for_model(instance)
        Thumbnail.objects.filter(
            content_type=content_type,
            object_id=instance.pk,
        ).delete()
    except Exception:  # pylint: disable=broad-exception-caught
        logger.warning("Failed to delete all thumbnails", exc_info=True)


def get_thumbnail_url(instance, field_name):
    """Return the thumbnail URL for a model instance + field.

    Checks a prefetch cache (_thumbnail_cache) first to avoid N+1 queries.
    Falls back to a DB query, then to the original image URL.
    Returns "" if the field itself has no image.
    """
    from base.models import Thumbnail

    image_field = getattr(instance, field_name, None)
    if not image_field:
        return ""

    # 1. Check the prefetch cache (set by prefetch_thumbnails).
    cache = getattr(instance, "_thumbnail_cache", None)
    if cache is not None:
        thumb_url = cache.get(field_name)
        if thumb_url:
            return thumb_url
        # Field not in cache = no thumbnail exists; fall through to original.
        return image_field.url if image_field else ""

    # 2. No cache — single DB lookup (old behaviour).
    try:
        content_type = ContentType.objects.get_for_model(instance)
        thumb = Thumbnail.objects.get(
            content_type=content_type,
            object_id=instance.pk,
            field_name=field_name,
        )
        if thumb.image:
            return thumb.image.url
    except Thumbnail.DoesNotExist:
        pass

    return image_field.url if image_field else ""


def prefetch_thumbnails(instances, model_cls=None):
    """Bulk-load thumbnails for a list of model instances (eliminates N+1).

    Attaches a `_thumbnail_cache` dict to each instance mapping
    field_name → thumbnail URL.

    Usage in views:
        items = list(OrderItem.objects.filter(...))
        prefetch_thumbnails(items)
        # now item.sample_thumbnail_url uses the cache — zero extra queries

    Works with mixed model types when model_cls is not specified.
    """
    from base.models import Thumbnail

    if not instances:
        return instances

    if model_cls is None:
        model_cls = type(instances[0])

    content_type = ContentType.objects.get_for_model(model_cls)
    instance_pks = [inst.pk for inst in instances]

    thumbs = Thumbnail.objects.filter(
        content_type=content_type,
        object_id__in=instance_pks,
    ).only("object_id", "field_name", "image")

    # Build lookup: {object_id: {field_name: url}}
    lookup = defaultdict(dict)
    for thumb in thumbs:
        if thumb.image:
            lookup[thumb.object_id][thumb.field_name] = thumb.image.url

    # Attach cache to each instance.
    for inst in instances:
        inst._thumbnail_cache = lookup.get(inst.pk, {})  # pylint: disable=protected-access

    return instances


def process_model_instance(instance):
    """Process all image fields on a registered model instance.

    Called by the post_save signal. Iterates over ImageField/FileField
    fields, generating thumbnails for each non-empty image field.
    Uses per-model max_dim/quality config from register_image_model().
    """
    from django.db.models.fields.files import ImageField

    model_cls = type(instance)
    config = IMAGE_MODEL_CONFIG.get(model_cls)
    if config is None:
        return

    max_dim = config["max_dim"]
    quality = config["quality"]

    for field in model_cls._meta.get_fields():
        if not isinstance(field, ImageField):
            continue
        image_value = getattr(instance, field.name)
        if not image_value:
            delete_thumbnail(instance, field.name)
        else:
            save_thumbnail(instance, field.name, image_value, max_dim=max_dim, quality=quality)
