"""
Order app models.

Manages the order/invoice lifecycle:
- Stage / Workflow / WorkflowStage: Dynamic workflow engine (admin-configurable)
- Order: One invoice = one customer visit (has multiple pieces and services)
- OrderItem: One stitching piece inside an order
- OrderItemStageHistory: Audit trail for every stage transition
- DesignWork: Maggam/machine design work data (image, amount) — data only, no workflow
- ServiceType: Master list of simple services (dynamic, admin-managed)
- OrderService: Simple flat service attached to an order (saree fall, folding, etc.)
- OrderServiceImage: Multiple reference images for a service
"""

from django.db import models
from django.conf import settings
from django.contrib.auth.models import Group
from django.utils import timezone
from django.core.validators import FileExtensionValidator

from base.manager import SoftDeleteModel, validate_file_size
from base.utility import StringProcessor
from base.thumbnail import get_thumbnail_url, register_image_model

from customer.models import Customer
from garment.models import GarmentType
from measurement.models import CustomerMeasurement

User = settings.AUTH_USER_MODEL


# ─────────────────────────────────────────────
# STAGE  (a single step in the production process)
# ─────────────────────────────────────────────

class Stage(models.Model):
    """
    Represents a single step in the production process.
    Linked to a Django Group (role) so the system auto-filters
    tasks for users based on their group memberships.

    Stages without a role (Pending, Ready, Delivered) are system
    stages that don't require a specific master.
    """

    name  = models.CharField(max_length=100, unique=True)
    order = models.IntegerField(
        help_text="Global hierarchy number for ordering stages"
    )
    role  = models.ForeignKey(
        Group,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="stages",
        help_text="The group/role that handles this stage (blank for system stages)",
    )

    class Meta:
        """Meta options for Stage."""

        ordering = ["order"]
        indexes = [
            models.Index(fields=["role", "order"]),
        ]

    def __str__(self):
        return str(self.name)


# ─────────────────────────────────────────────
# WORKFLOW + WORKFLOW STAGE
# ─────────────────────────────────────────────

class Workflow(models.Model):
    """
    A named sequence of Stages for a specific item type.
    E.g. "Direct Flow", "Maggam Flow", "Machine Flow".
    Admin can create new workflows without code changes.
    """

    name   = models.CharField(max_length=100, unique=True)
    stages = models.ManyToManyField(Stage, through="WorkflowStage")

    def __str__(self):
        return str(self.name)

    def get_ordered_stages(self):
        """Return stages in workflow order."""
        return self.workflowstage_set.select_related("stage").order_by("order")


class WorkflowStage(models.Model):
    """
    Through-model that defines the position of a Stage
    within a specific Workflow.
    """

    workflow = models.ForeignKey(Workflow, on_delete=models.CASCADE)
    stage    = models.ForeignKey(Stage, on_delete=models.CASCADE)
    order    = models.IntegerField(help_text="Position within this workflow (1-based)")

    class Meta:
        """Meta options for WorkflowStage."""

        ordering = ["order"]
        unique_together = [("workflow", "stage"), ("workflow", "order")]
        indexes = [
            models.Index(fields=["workflow", "order"]),
            models.Index(fields=["stage"]),
        ]

    def __str__(self):
        return f"{self.workflow.name} → Step {self.order}: {self.stage.name}"


# ─────────────────────────────────────────────
# ORDER
# ─────────────────────────────────────────────

class Order(SoftDeleteModel):
    """
    One order = one invoice = one customer visit.
    An order can have multiple OrderItems (stitching pieces)
    and multiple OrderServices (simple flat services).
    Payment balance = total_amount - sum of all Payment rows.
    """

    class Status(models.TextChoices):
        """Order status choices."""

        DRAFT     = "draft",     "Draft"
        CONFIRMED = "confirmed", "Confirmed"
        COMPLETED = "completed", "Completed"   # all pieces ready
        DELIVERED = "delivered", "Delivered"   # handed to customer
        CANCELLED = "cancelled", "Cancelled"

    customer       = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="orders")
    invoice_number = models.CharField(max_length=50, unique=True, blank=True)  # auto-generated: BQ-2026-001
    order_date     = models.DateField(default=timezone.now)
    status         = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    total_amount   = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    notes          = models.TextField(blank=True)
    created_by     = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="orders_created")
    created_at     = models.DateTimeField(auto_now_add=True)
    updated_at     = models.DateTimeField(auto_now=True)

    class Meta:
        """Meta options and DB indexes for Order."""

        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["is_deleted", "created_at"]),
            models.Index(fields=["status", "is_deleted"]),
            models.Index(fields=["customer", "is_deleted"]),
            models.Index(fields=["order_date"]),
        ]

    def __str__(self):
        return f"{self.invoice_number} — {self.customer.name}"

    @staticmethod
    def generate_invoice_number():
        """Generate next invoice number: BQ-YYYY-NNN"""
        year = timezone.now().year
        prefix = f"BQ-{year}-"
        last_order = (
            Order.all_objects.filter(invoice_number__startswith=prefix)
            .order_by("-invoice_number")
            .first()
        )
        if last_order:
            last_num = int(last_order.invoice_number.split("-")[-1])
            next_num = last_num + 1
        else:
            next_num = 1
        return f"{prefix}{next_num:03d}"

    def save(self, *args, **kwargs):
        """Auto-generate invoice number and normalise notes on save."""
        if not self.invoice_number:
            self.invoice_number = Order.generate_invoice_number()
        self.notes = StringProcessor(self.notes).toTitle()
        super().save(*args, **kwargs)

    def recalculate_total(self):
        """
        Recalculate total_amount from:
          1. OrderItem base prices + urgency surcharges
          2. OrderItemAddOn amounts
          3. DesignWork amounts
          4. OrderService amounts (unit_price × quantity)
        """
        from django.db.models import Sum, Case, When, F, DecimalField, ExpressionWrapper

        # 1. Base price + urgency surcharge
        items_total = (
            self.items.filter(is_deleted=False)
            .aggregate(
                total=Sum(
                    Case(
                        When(is_urgent=True, then=F("price") + F("urgency_surcharge")),
                        default=F("price"),
                        output_field=DecimalField(),
                    )
                )
            )["total"]
        ) or 0

        # 2. Add-ons total
        addons_total = (
            OrderItemAddOn.objects.filter(
                order_item__order=self,
                order_item__is_deleted=False,
            )
            .aggregate(total=Sum("amount"))["total"]
        ) or 0

        # 3. Design work total
        design_total = (
            DesignWork.objects.filter(
                order_item__order=self,
                order_item__is_deleted=False,
            )
            .aggregate(total=Sum("amount"))["total"]
        ) or 0

        # 4. Services total (unit_price × quantity)
        services_total = (
            self.services.aggregate(
                total=Sum(
                    ExpressionWrapper(
                        F("unit_price") * F("quantity"),
                        output_field=DecimalField(),
                    )
                )
            )["total"]
        ) or 0

        self.total_amount = items_total + addons_total + design_total + services_total
        self.save(update_fields=["total_amount", "updated_at"])

    def check_delivery_status(self):
        """
        Check if all items and services are delivered/completed.
        If they are, change the order status to Delivered.
        """
        if self.status == self.Status.DELIVERED:
            return
            
        has_items = self.items.filter(is_deleted=False).exists()
        has_services = self.services.exists()
        
        if not has_items and not has_services:
            return
            
        all_items_delivered = not self.items.filter(is_deleted=False, is_delivered=False).exists()
        all_services_completed = not self.services.filter(is_completed=False).exists()
        
        if all_items_delivered and all_services_completed:
            self.status = self.Status.DELIVERED
            self.save(update_fields=["status", "updated_at"])

    def clean(self):
        super().clean()
        if self.status == self.Status.DELIVERED:
            un_delivered_items = self.items.filter(is_deleted=False, is_delivered=False).exists()
            un_completed_services = self.services.filter(is_completed=False).exists()
            if un_delivered_items or un_completed_services:
                from django.core.exceptions import ValidationError
                raise ValidationError({
                    "status": "Cannot mark order as Delivered until all items and services are delivered."
                })


# ─────────────────────────────────────────────
# ORDER ITEM
# ─────────────────────────────────────────────

class OrderItem(SoftDeleteModel):
    """
    Each row = one stitching piece inside an order.
    One order can have N pieces, each with its own:
      - garment type
      - base measurement (from saved customer profile)
      - delivery / trial / function dates
      - pricing (base + add-on + urgency surcharge)
      - cloth & pattern images

    Production stages are tracked via the Workflow engine:
      OrderItem.workflow → which flow this item follows
      OrderItem.current_stage → current position in the workflow
      OrderItemStageHistory → audit trail of every stage transition

    Design work data (image, amount) is still stored in DesignWork.
    """

    order            = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    item_number      = models.CharField(max_length=50, unique=True, blank=True)

    # ── Workflow engine fields ──
    workflow         = models.ForeignKey(
        Workflow, on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="order_items",
        help_text="The workflow this item follows",
    )
    current_stage    = models.ForeignKey(
        Stage, on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="current_items",
        help_text="The current stage of this item in its workflow",
    )
    garment_type     = models.ForeignKey(GarmentType, on_delete=models.PROTECT, related_name="order_items")

    # Measurements
    base_measurement = models.ForeignKey(
        CustomerMeasurement,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="order_items",
        help_text="The saved customer profile used as the base for this piece",
    )
    is_sample_given    = models.BooleanField(default=False)   # customer provided a sample garment (blouse etc.) for reference
    sample_image       = models.ImageField(
        upload_to="orders/samples/", blank=True, null=True,
        verbose_name="Sample Image",
        validators=[FileExtensionValidator(["jpg", "jpeg", "png", "webp"]), validate_file_size],
    )

    # Pricing
    price            = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    is_urgent        = models.BooleanField(default=False)
    urgency_surcharge = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    # Dates
    delivery_date    = models.DateField(null=True, blank=True)
    trial_date       = models.DateField(null=True, blank=True)
    function_date    = models.DateField(null=True, blank=True)

    # Images
    cloth_image        = models.ImageField(
        upload_to="orders/cloth/", blank=True, null=True,
        verbose_name="Cloth Image",
        validators=[FileExtensionValidator(["jpg", "jpeg", "png", "webp"]), validate_file_size],
    )

    # Delivery
    is_delivered     = models.BooleanField(default=False)

    # Notes
    special_notes      = models.TextField(blank=True)              # extra tailor instructions
    style_notes        = models.TextField(blank=True)              # design/style instructions
    voice_note         = models.FileField(
        upload_to="orders/voice_notes/", blank=True, null=True,
        help_text="Audio instructions",
        validators=[FileExtensionValidator(["mp3", "wav", "ogg", "aac", "m4a"]), validate_file_size],
    )

    created_at       = models.DateTimeField(auto_now_add=True)
    updated_at       = models.DateTimeField(auto_now=True)

    class Meta:
        """Meta options and DB indexes for OrderItem."""

        indexes = [
            models.Index(fields=["is_deleted", "order"]),
            models.Index(fields=["is_deleted", "current_stage"]),
            models.Index(fields=["is_deleted", "is_delivered"]),
            models.Index(fields=["is_deleted", "is_urgent", "delivery_date"]),
            models.Index(fields=["workflow", "current_stage"]),
            models.Index(fields=["created_at"]),
        ]

    def __str__(self):
        return f"{self.item_number or self.order.invoice_number} — {self.garment_type.name}"

    def clean(self):
        super().clean()
        if self.is_delivered:
            from django.core.exceptions import ValidationError
            # Workflow check: current_stage must have reached "Ready" or "Delivered"
            if self.current_stage:
                ready_or_later = self.current_stage.order >= 5  # Ready=5, Delivered=6
                if not ready_or_later:
                    raise ValidationError({
                        "is_delivered": "Cannot mark item as delivered before all production stages are completed."
                    })

    def generate_item_number(self):
        """Generate next item number: BQ-2026-001-01"""
        if not self.order_id:
            return ""
        base_prefix = f"{self.order.invoice_number}-"
        last_item = (
            OrderItem.all_objects.filter(item_number__startswith=base_prefix)
            .order_by("-item_number")
            .first()
        )
        if last_item and last_item.item_number:
            try:
                last_num = int(last_item.item_number.split("-")[-1])
                next_num = last_num + 1
            except ValueError:
                next_num = 1
        else:
            next_num = 1
        return f"{base_prefix}{next_num:02d}"

    def save(self, *args, **kwargs):
        """Auto-generate item number and normalise notes on save."""
        if not self.item_number and self.order_id:
            self.item_number = self.generate_item_number()
        self.special_notes = StringProcessor(self.special_notes).toTitle()
        self.style_notes = StringProcessor(self.style_notes).toTitle()
        super().save(*args, **kwargs)
        if self.order_id:
            self.order.check_delivery_status()

    @property
    def add_on_total(self):
        """Sum of all add-on charges."""
        return self.add_ons.aggregate(models.Sum("amount"))["amount__sum"] or 0

    @property
    def design_total(self):
        """Sum of design work amount."""
        design = getattr(self, "design_work", None)
        return design.amount if design else 0

    @property
    def final_price(self):
        """Total price including base, add-ons, design work, and urgency surcharge."""
        base = self.price + self.add_on_total + self.design_total
        return base + (self.urgency_surcharge if self.is_urgent else 0)

    @property
    def can_edit_design_work(self):
        """
        Check if design work (Maggam/Machine) can be edited/added/removed for this item.
        It is NOT editable if:
        - The item is delivered.
        - Cutting has already been completed (current stage order > Cutting's order).
        - Design work (Maggam/Machine) has already been completed (current stage order > Maggam/Machine Work's order).
        """
        if self.is_delivered:
            return False

        if not self.current_stage:
            return True  # Draft or uninitialized

        # Get Cutting stage order
        cutting_stage = Stage.objects.filter(name="Cutting").first()
        if cutting_stage and self.current_stage.order > cutting_stage.order:
            return False

        # If workflow is Maggam/Machine Flow, check if the design stage is already completed
        if self.workflow:
            if self.workflow.name == "Maggam Flow":
                maggam_stage = Stage.objects.filter(name="Maggam Work").first()
                if maggam_stage and self.current_stage.order > maggam_stage.order:
                    return False
            elif self.workflow.name == "Machine Flow":
                machine_stage = Stage.objects.filter(name="Machine Work").first()
                if machine_stage and self.current_stage.order > machine_stage.order:
                    return False

        return True

    # ── Workflow helpers ──

    def get_next_stage(self):
        """Returns the next Stage in this item's workflow, or None if at the end."""
        if not self.workflow or not self.current_stage:
            return None
        stages = list(self.workflow.workflowstage_set.order_by("order"))
        stage_ids = [ws.stage_id for ws in stages]
        if self.current_stage_id in stage_ids:
            idx = stage_ids.index(self.current_stage_id)
            if idx + 1 < len(stage_ids):
                return stages[idx + 1].stage
        return None

    def get_previous_stage(self):
        """Returns the previous Stage in this item's workflow, or None."""
        if not self.workflow or not self.current_stage:
            return None
        stages = list(self.workflow.workflowstage_set.order_by("order"))
        stage_ids = [ws.stage_id for ws in stages]
        if self.current_stage_id in stage_ids:
            idx = stage_ids.index(self.current_stage_id)
            if idx - 1 >= 0:
                return stages[idx - 1].stage
        return None

    @property
    def overall_status(self):
        """Get current stage name as status string."""
        if self.is_delivered:
            return "delivered"
        if self.current_stage:
            return self.current_stage.name.lower().replace(" ", "_")
        return "pending"

    @property
    def overall_status_display(self):
        """Human-readable display of the current stage."""
        if self.is_delivered:
            return "Delivered"
        if self.current_stage:
            return self.current_stage.name
        return "Pending"

    @property
    def has_design_work(self):
        """Check if this item has design work."""
        return getattr(self, "design_work", None) is not None

    @property
    def current_assignee(self):
        """Return the user currently assigned to this item's active stage, or None."""
        if not self.current_stage:
            return None
        history = self.stage_history.filter(
            stage=self.current_stage,
            completed_at__isnull=True,
            assigned_to__isnull=False,
        ).select_related("assigned_to").last()
        return history.assigned_to if history else None

    @property
    def sample_thumbnail_url(self):
        """Return thumbnail URL for the sample image."""
        return get_thumbnail_url(self, "sample_image")

    @property
    def cloth_thumbnail_url(self):
        """Return thumbnail URL for the cloth image."""
        return get_thumbnail_url(self, "cloth_image")


# ─────────────────────────────────────────────
# DESIGN WORK  (data-only — workflow handled by Stage system)
# ─────────────────────────────────────────────

class DesignWork(models.Model):
    """
    Maggam or machine design work data for an order item.
    Only created when the item requires design work.

    This model stores design-specific DATA (image, amount, type).
    Workflow tracking (assignment, completion, timing) is handled
    by the Stage system via OrderItemStageHistory.
    """

    class WorkType(models.TextChoices):
        """Design work type choices."""

        MAGGAM  = "maggam",  "Maggam Work"
        MACHINE = "machine", "Machine Work"

    order_item   = models.OneToOneField(OrderItem, on_delete=models.CASCADE, related_name="design_work")
    work_type    = models.CharField(max_length=20, choices=WorkType.choices)
    design_image = models.ImageField(
        upload_to="orders/blouse_designs/", blank=True, null=True,
        verbose_name="Design Image",
        validators=[FileExtensionValidator(["jpg", "jpeg", "png", "webp"]), validate_file_size],
    )
    amount       = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="Design Amount")
    notes        = models.TextField(blank=True)
    created_at   = models.DateTimeField(auto_now_add=True)

    class Meta:
        """Meta options and DB indexes for DesignWork."""

        indexes = [
            models.Index(fields=["work_type"]),
            models.Index(fields=["created_at"]),
        ]

    def __str__(self):
        return f"{self.get_work_type_display()} — {self.order_item}"

    @property
    def thumbnail_url(self):
        """Return thumbnail URL for the design image."""
        return get_thumbnail_url(self, "design_image")


# ─────────────────────────────────────────────
# ORDER ITEM STAGE HISTORY  (audit trail)
# ─────────────────────────────────────────────

class OrderItemStageHistory(models.Model):
    """
    Every stage transition is logged here.
    Tracks who was assigned, when it started, when it completed.
    Enables time reports and full audit trail.
    """

    order_item   = models.ForeignKey(
        OrderItem, on_delete=models.CASCADE, related_name="stage_history"
    )
    stage        = models.ForeignKey(
        Stage, on_delete=models.SET_NULL, null=True, related_name="history_entries"
    )
    assigned_to  = models.ForeignKey(
        User, on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="stage_history",
    )
    started_at   = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    note         = models.TextField(blank=True)

    class Meta:
        """Meta options and DB indexes for OrderItemStageHistory."""

        ordering = ["started_at"]
        verbose_name_plural = "Order item stage histories"
        indexes = [
            models.Index(fields=["order_item", "started_at"]),
            models.Index(fields=["assigned_to", "completed_at"]),
            models.Index(fields=["stage", "completed_at"]),
            models.Index(fields=["completed_at"]),
        ]

    def __str__(self):
        return f"{self.order_item} → {self.stage} ({self.assigned_to or 'unassigned'})"


# ─────────────────────────────────────────────
# ORDER ITEM ADD-ON
# ─────────────────────────────────────────────

class OrderItemAddOn(models.Model):
    """
    Itemized add-on charges for an order item.
    e.g. Lining 200, Piping 150, Padding 100
    """

    order_item = models.ForeignKey(OrderItem, on_delete=models.CASCADE, related_name="add_ons")
    name       = models.CharField(max_length=100)              # e.g. "Lining", "Piping"
    amount     = models.DecimalField(max_digits=10, decimal_places=2)
    notes      = models.CharField(max_length=255, blank=True)  # optional detail
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        """Normalise name and notes to title-case before saving."""
        self.name = StringProcessor(self.name).toTitle()
        self.notes = StringProcessor(self.notes).toTitle()
        super().save(*args, **kwargs)

    class Meta:
        """Meta options and DB indexes for OrderItemAddOn."""

        indexes = [
            models.Index(fields=["order_item", "created_at"]),
        ]

    def __str__(self):
        return f"{self.name}: {self.amount}"


# ─────────────────────────────────────────────
# ORDER ITEM DESIGN IMAGE
# ─────────────────────────────────────────────

class OrderItemDesignImage(models.Model):
    """
    Multiple design reference images for an order item.
    Used for general reference images (front, back, neck, hand, etc.)
    and also for blouse maggam/machine work design references.
    """

    order_item = models.ForeignKey(OrderItem, on_delete=models.CASCADE, related_name="design_images")
    image      = models.ImageField(
        upload_to="orders/designs/",
        validators=[FileExtensionValidator(["jpg", "jpeg", "png", "webp"]), validate_file_size],
    )
    caption    = models.CharField(max_length=150, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        """Meta options and DB indexes for OrderItemDesignImage."""

        indexes = [
            models.Index(fields=["order_item", "created_at"]),
        ]

    def __str__(self):
        return f"Design #{self.pk} for {self.order_item}"

    @property
    def thumbnail_url(self):
        """Return thumbnail URL for the design reference image."""
        return get_thumbnail_url(self, "image")


# ─────────────────────────────────────────────
# SERVICE TYPE  (master list — admin managed)
# ─────────────────────────────────────────────

class ServiceType(models.Model):
    """
    Master list of simple services.
    Add new services from admin — no code change or migration needed.

    Examples: Saree Fall, Saree Folding, Blouse Alteration, Zip Fix …
    """

    name       = models.CharField(max_length=100, unique=True)
    is_active  = models.BooleanField(default=True, help_text="Uncheck to hide from UI without deleting")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        """Meta options and DB indexes for ServiceType."""

        ordering = ["name"]
        indexes = [
            models.Index(fields=["is_active", "name"]),
        ]

    def __str__(self):
        return str(self.name)


# ─────────────────────────────────────────────
# ORDER SERVICE
# ─────────────────────────────────────────────

class OrderService(models.Model):
    """
    A simple flat service attached to an order.
    No production stages, no master assignment.
    Appears on invoice; staff marks it done when complete.

    Examples: Saree Fall x2, Saree Folding x1
    """

    order        = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="services")
    service_type = models.ForeignKey(ServiceType, on_delete=models.PROTECT, related_name="order_services")
    quantity     = models.PositiveIntegerField(default=1)
    unit_price   = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    delivery_date = models.DateField(null=True, blank=True)
    is_completed = models.BooleanField(default=False)
    notes        = models.CharField(max_length=255, blank=True)
    voice_note   = models.FileField(
        upload_to="orders/services/voice_notes/",
        blank=True, null=True,
        help_text="Audio instructions for this service",
        validators=[FileExtensionValidator(["mp3", "wav", "ogg", "aac", "m4a"]), validate_file_size],
    )
    created_at   = models.DateTimeField(auto_now_add=True)

    class Meta:
        """Meta options and DB indexes for OrderService."""

        indexes = [
            models.Index(fields=["order", "is_completed"]),
            models.Index(fields=["order", "created_at"]),
            models.Index(fields=["service_type", "is_completed"]),
            models.Index(fields=["delivery_date", "is_completed"]),
        ]

    def __str__(self):
        return f"{self.service_type.name} x{self.quantity} — {self.total_price}"

    @property
    def total_price(self):
        """unit_price × quantity — not stored, always computed."""
        return self.unit_price * self.quantity

    def save(self, *args, **kwargs):
        """Normalise notes and trigger delivery status check on save."""
        self.notes = StringProcessor(self.notes).toTitle()
        super().save(*args, **kwargs)
        if self.order_id:
            self.order.check_delivery_status()

    def delete(self, *args, **kwargs):
        """Hard-delete this service and recheck order delivery status."""
        order = self.order
        super().delete(*args, **kwargs)
        order.check_delivery_status()


# ─────────────────────────────────────────────
# ORDER SERVICE IMAGE
# ─────────────────────────────────────────────

class OrderServiceImage(models.Model):
    """
    Multiple reference images for an order service.
    e.g. photo of the saree showing where fall needs to be attached.
    """

    service    = models.ForeignKey(OrderService, on_delete=models.CASCADE, related_name="images")
    image      = models.ImageField(
        upload_to="orders/services/images/",
        validators=[FileExtensionValidator(["jpg", "jpeg", "png", "webp"]), validate_file_size],
    )
    caption    = models.CharField(max_length=150, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        """Meta options and DB indexes for OrderServiceImage."""

        indexes = [
            models.Index(fields=["service", "created_at"]),
        ]

    def __str__(self):
        return f"Image #{self.pk} for {self.service}"

    @property
    def thumbnail_url(self):
        """Return thumbnail URL for the service reference image."""
        return get_thumbnail_url(self, "image")


register_image_model(OrderItem)
register_image_model(DesignWork)
register_image_model(OrderItemDesignImage)
register_image_model(OrderServiceImage)
