"""
Management command to regenerate all thumbnails for registered image models.

Usage:
    python manage.py regenerate_thumbnails          # all models
    python manage.py regenerate_thumbnails --model OrderItem
    python manage.py regenerate_thumbnails --model OrderItem --model DesignWork
    python manage.py regenerate_thumbnails --force   # skip source_name check, regen everything
"""

from django.core.management.base import BaseCommand
from django.db.models.fields.files import ImageField

from base.thumbnail import IMAGE_MODEL_CONFIG, save_thumbnail, delete_thumbnail


class Command(BaseCommand):
    """Management command to regenerate WebP thumbnails for all registered image models."""

    help = "Regenerate WebP thumbnails for all registered image models."

    def add_arguments(self, parser):
        parser.add_argument(
            "--model",
            action="append",
            dest="models",
            help="Only regenerate for specific model(s). Can be repeated.",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="Force regeneration even if source_name hasn't changed.",
        )

    def handle(self, *args, **options):
        """Execute thumbnail regeneration for all (or specified) registered models."""
        target_names = options.get("models") or []
        force = options.get("force", False)

        models_to_process = {}
        for model_cls, config in IMAGE_MODEL_CONFIG.items():
            if target_names and model_cls.__name__ not in target_names:
                continue
            models_to_process[model_cls] = config

        if not models_to_process:
            self.stderr.write(self.style.WARNING("No matching models found."))
            return

        total_generated = 0
        total_skipped = 0
        total_cleaned = 0

        for model_cls, config in models_to_process.items():
            model_name = model_cls.__name__
            max_dim = config["max_dim"]
            quality = config["quality"]

            image_fields = [
                f for f in model_cls._meta.get_fields()
                if isinstance(f, ImageField)
            ]

            if not image_fields:
                continue

            queryset = model_cls._default_manager.all()
            count = queryset.count()
            self.stdout.write(f"\n{model_name}: {count} instances, {len(image_fields)} image field(s)")

            for instance in queryset.iterator():
                for field in image_fields:
                    image_value = getattr(instance, field.name)
                    if not image_value:
                        delete_thumbnail(instance, field.name)
                        total_cleaned += 1
                        continue

                    if force:
                        # Force mode: always regenerate.
                        result = save_thumbnail(
                            instance, field.name, image_value,
                            max_dim=max_dim, quality=quality,
                        )
                    else:
                        # Normal: save_thumbnail skips if source unchanged.
                        result = save_thumbnail(
                            instance, field.name, image_value,
                            max_dim=max_dim, quality=quality,
                        )

                    if result:
                        total_generated += 1
                    else:
                        total_skipped += 1

            self.stdout.write(self.style.SUCCESS(f"  ✓ {model_name} done"))

        self.stdout.write(
            f"\nFinished: {total_generated} generated, "
            f"{total_skipped} skipped, {total_cleaned} cleaned."
        )
