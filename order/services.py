"""
Service layer for the order app.

Centralises all business logic so that views stay thin (HTTP-only)
and the same logic can be reused from management commands, Celery
tasks, or future API endpoints.

Usage from views:
    from order.services import workflow_svc, order_item_svc, order_svc

Exceptions:
    All service methods raise standard Django exceptions
    (PermissionDenied, ValidationError) which views can handle normally.
"""

import re

from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  WORKFLOW SERVICE
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

class WorkflowService:
    """
    Handles stage assignment, promotion, and delivery
    for an OrderItem inside its Workflow.
    """

    # ── assign ────────────────────────────────
    @staticmethod
    def assign_to_stage(item, master, allow_overwrite=True):
        """
        Assign *master* to the current stage of *item*.

        Validates:
          - Item's order is not Draft.
          - Item has a current stage.
          - Master belongs to the stage's role group.
          - If not allow_overwrite, checks if already assigned to someone else.

        Returns the OrderItemStageHistory row.
        """
        from .models import OrderItem, OrderItemStageHistory
        from django.db import transaction

        if item.order.status == "draft":
            raise PermissionDenied("Cannot assign tasks to an order in Draft state.")
        if not item.current_stage:
            raise PermissionDenied("This item has no workflow stage assigned.")

        # Group-role check
        if item.current_stage.role:
            if not master.groups.filter(pk=item.current_stage.role_id).exists():
                raise PermissionDenied(
                    f"Selected user is not in the '{item.current_stage.role.name}' group."
                )

        with transaction.atomic():
            # Lock the OrderItem to prevent concurrent write race conditions
            locked_item = OrderItem.objects.select_for_update().get(pk=item.pk)
            
            # Get the current open history record for this stage
            history = OrderItemStageHistory.objects.filter(
                order_item=locked_item,
                stage=locked_item.current_stage,
                completed_at__isnull=True
            ).select_for_update().last()

            if history:
                if history.assigned_to and history.assigned_to != master:
                    if not allow_overwrite:
                        raise ValidationError("This task has already been claimed or assigned to another worker.")
                
                history.assigned_to = master
                history.save(update_fields=["assigned_to"])
            else:
                history = OrderItemStageHistory.objects.create(
                    order_item=locked_item,
                    stage=locked_item.current_stage,
                    assigned_to=master
                )

        return history

    # ── promote ───────────────────────────────
    @staticmethod
    def promote_stage(item):
        """
        Complete the current stage and advance *item*
        to the next stage in its workflow.

        Automatically marks the item as delivered when
        it reaches the terminal ("Delivered") stage.

        Returns the new Stage, or None if already at the end.
        """
        from .models import OrderItemStageHistory

        if not item.current_stage or not item.workflow:
            raise PermissionDenied("This item has no workflow or stage.")

        # Close current history
        current_history = OrderItemStageHistory.objects.filter(
            order_item=item,
            stage=item.current_stage,
            completed_at__isnull=True,
        ).last()
        if current_history:
            current_history.completed_at = timezone.now()
            current_history.save(update_fields=["completed_at"])

        # Advance
        next_stage = item.get_next_stage()
        if next_stage:
            item.current_stage = next_stage
            item.save(update_fields=["current_stage", "updated_at"])

            OrderItemStageHistory.objects.create(
                order_item=item,
                stage=next_stage,
            )

            # Terminal stage → auto-deliver
            if next_stage.name == "Delivered":
                item.is_delivered = True
                item.save(update_fields=["is_delivered", "updated_at"])

        return next_stage

    # ── mark delivered ────────────────────────
    @staticmethod
    def mark_delivered(item):
        """
        Mark an item as delivered.

        Pre-condition: item must be at "Ready" stage or later
        (checked via Stage.order >= 5).

        Also advances to the "Delivered" stage if currently at "Ready".
        """
        from .models import OrderItemStageHistory

        if item.current_stage and item.current_stage.order < 5:
            raise PermissionDenied(
                "Cannot mark as delivered until all production stages are completed."
            )

        item.is_delivered = True
        item.save(update_fields=["is_delivered", "updated_at"])

        # If at "Ready", push to "Delivered" stage
        if item.current_stage and item.current_stage.name == "Ready":
            delivered_stage = item.get_next_stage()
            if delivered_stage:
                current_history = OrderItemStageHistory.objects.filter(
                    order_item=item,
                    stage=item.current_stage,
                    completed_at__isnull=True,
                ).last()
                if current_history:
                    current_history.completed_at = timezone.now()
                    current_history.save(update_fields=["completed_at"])

                item.current_stage = delivered_stage
                item.save(update_fields=["current_stage", "updated_at"])
                OrderItemStageHistory.objects.create(
                    order_item=item,
                    stage=delivered_stage,
                    completed_at=timezone.now(),
                )


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  ORDER SERVICE  (order-level operations)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

class OrderOpsService:
    """
    Order-level operations: confirm, recalculate totals,
    check delivery.
    """

    @staticmethod
    def confirm(order):
        """
        Transition an order from Draft → Confirmed.
        Auto-advances all items from 'Pending' to their first active production stage.

        Raises ValidationError if the order has no items or services.
        Returns True on success.
        """
        from .models import Order

        if order.status != Order.Status.DRAFT:
            return False

        has_items = order.items.filter(is_deleted=False).exists()
        has_services = order.services.exists()
        if not has_items and not has_services:
            raise ValidationError("Cannot confirm an order without items or services.")

        order.status = Order.Status.CONFIRMED
        order.save(update_fields=["status", "updated_at"])

        # Push items from "Pending" to their first real production stage
        for item in order.items.filter(is_deleted=False):
            if item.current_stage and item.current_stage.name == "Pending":
                workflow_svc.promote_stage(item)

        return True


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  ORDER ITEM SERVICE  (item-level helpers)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

class OrderItemService:
    """
    Centralised helpers for creating/updating OrderItem
    sub-objects: add-ons, design work, design images, workflow init.

    These replace the duplicated `_save_*` private methods
    that existed in both Create and Update views.
    """

    # ── workflow initialisation ────────────────
    @staticmethod
    def initialize_workflow(item):
        """
        Set the default workflow and starting stage for a newly created item.

        - If item already has a workflow (e.g. set by save_design_work for
          maggam/machine), only ensures current_stage is set to 'Pending'.
        - If item has no workflow, assigns 'Direct Flow' and sets current_stage
          to 'Pending'.

        Must be called AFTER save_design_work (which may set a specific workflow).
        """
        from .models import Workflow, Stage, OrderItemStageHistory

        pending_stage = Stage.objects.filter(name="Pending").first()
        if not pending_stage:
            return  # safety — seed data missing

        if not item.workflow:
            # Default to Direct Flow for items without design work
            default_wf = Workflow.objects.filter(name="Direct Flow").first()
            if default_wf:
                item.workflow = default_wf

        if not item.current_stage:
            item.current_stage = pending_stage

        item.save(update_fields=["workflow", "current_stage", "updated_at"])

        # Create initial stage history entry
        if not OrderItemStageHistory.objects.filter(
            order_item=item, stage=pending_stage
        ).exists():
            OrderItemStageHistory.objects.create(
                order_item=item,
                stage=pending_stage,
            )

    # ── add-ons ───────────────────────────────
    @staticmethod
    def save_addons_from_post(item, post_data):
        """
        Parse POST data for addon_name_<suffix> / addon_amount_<suffix>
        keys and create OrderItemAddOn rows.

        Call *after* saving the item.
        """
        from .models import OrderItemAddOn

        addon_key_re = re.compile(r"^addon_name_(\w+)$")
        for key in post_data:
            m = addon_key_re.match(key)
            if not m:
                continue
            suffix = m.group(1)
            name = post_data.get(f"addon_name_{suffix}")
            amount_str = post_data.get(f"addon_amount_{suffix}")
            notes = post_data.get(f"addon_notes_{suffix}", "")

            if name and amount_str:
                try:
                    amount = float(amount_str)
                    OrderItemAddOn.objects.create(
                        order_item=item,
                        name=name,
                        amount=amount,
                        notes=notes,
                    )
                except ValueError:
                    pass

    # ── design work ───────────────────────────
    @staticmethod
    def adjust_stage_for_workflow_change(item, old_workflow):
        """
        Adjust current_stage and stage_history of a confirmed item
        when its workflow is changed.
        """
        from .models import Stage, OrderItemStageHistory, Order

        if not item.order_id or item.order.status == Order.Status.DRAFT:
            return

        new_workflow = item.workflow
        if old_workflow == new_workflow:
            return

        # If the item was in a design stage (Maggam Work or Machine Work) and design work is removed:
        # We need to move it to Cutting.
        if old_workflow and old_workflow.name in ["Maggam Flow", "Machine Flow"] and (not new_workflow or new_workflow.name == "Direct Flow"):
            if item.current_stage and item.current_stage.name in ["Maggam Work", "Machine Work"]:
                cutting_stage = Stage.objects.filter(name="Cutting").first()
                if cutting_stage:
                    OrderItemService._transition_item_stage(item, cutting_stage)

        # If we are adding design work (Direct Flow -> Maggam/Machine Flow),
        # or changing design work type (Maggam -> Machine, Machine -> Maggam):
        elif new_workflow and new_workflow.name in ["Maggam Flow", "Machine Flow"]:
            # If the item is before Ready stage, transition it to the design stage
            if item.current_stage and item.current_stage.order < 5:
                target_stage_name = "Maggam Work" if new_workflow.name == "Maggam Flow" else "Machine Work"
                target_stage = Stage.objects.filter(name=target_stage_name).first()
                if target_stage:
                    OrderItemService._transition_item_stage(item, target_stage)

    @staticmethod
    def _transition_item_stage(item, target_stage):
        """Helper to change current stage, close current history, and open new history."""
        from .models import OrderItemStageHistory
        from django.utils import timezone

        if item.current_stage == target_stage:
            return

        # Close current open stage history entry
        current_history = OrderItemStageHistory.objects.filter(
            order_item=item,
            stage=item.current_stage,
            completed_at__isnull=True
        ).last()
        if current_history:
            current_history.completed_at = timezone.now()
            current_history.save(update_fields=["completed_at"])

        # Update item's current stage
        item.current_stage = target_stage
        item.save(update_fields=["current_stage", "updated_at"])

        # Create new history entry
        OrderItemStageHistory.objects.create(
            order_item=item,
            stage=target_stage,
            started_at=timezone.now()
        )

    # ── design work ───────────────────────────
    @staticmethod
    def save_design_work(item, cleaned_data, *, is_update=False):
        """
        Create or update DesignWork from form cleaned_data.

        If *is_update* is True, uses get_or_create; otherwise always creates.
        Auto-switches workflow to match work type (Maggam/Machine Flow).

        If design work is disabled (has_design_work=False on update),
        deletes any existing DesignWork.
        """
        from .models import DesignWork, Workflow

        has_dw = cleaned_data.get("has_design_work")

        if not has_dw:
            if is_update:
                DesignWork.objects.filter(order_item=item).delete()
                # Revert workflow back to Direct Flow
                wf = Workflow.objects.filter(name="Direct Flow").first()
                if wf:
                    old_wf = item.workflow
                    item.workflow = wf
                    item.save(update_fields=["workflow"])
                    OrderItemService.adjust_stage_for_workflow_change(item, old_wf)
            return None

        work_type = cleaned_data["design_work_type"]
        amount = cleaned_data.get("design_amount") or 0
        design_img = cleaned_data.get("design_image")

        if is_update:
            dw, created = DesignWork.objects.get_or_create(
                order_item=item,
                defaults={"work_type": work_type, "amount": amount},
            )
            if not created:
                dw.work_type = work_type
                dw.amount = amount
            if design_img:
                dw.design_image = design_img
            dw.save()
        else:
            dw = DesignWork.objects.create(
                order_item=item,
                work_type=work_type,
                amount=amount,
            )
            if design_img:
                dw.design_image = design_img
                dw.save(update_fields=["design_image"])

        # Auto-switch workflow (current_stage will be set by initialize_workflow)
        if work_type == DesignWork.WorkType.MAGGAM:
            wf = Workflow.objects.filter(name="Maggam Flow").first()
        else:
            wf = Workflow.objects.filter(name="Machine Flow").first()
        if wf:
            old_wf = item.workflow
            item.workflow = wf
            item.save(update_fields=["workflow"])
            OrderItemService.adjust_stage_for_workflow_change(item, old_wf)

        return dw

    # ── design images ─────────────────────────
    @staticmethod
    def save_design_images(item, files_list):
        """
        Create OrderItemDesignImage rows from a list of uploaded files.

        Args:
            item: OrderItem instance
            files_list: request.FILES.getlist("design_images")
        """
        from .models import OrderItemDesignImage

        for image in files_list:
            OrderItemDesignImage.objects.create(order_item=item, image=image)

    @staticmethod
    def delete_design_images(item, post_data):
        """
        Delete design images where POST contains
        delete_design_image_<pk> keys.
        """
        from .models import OrderItemDesignImage

        delete_key_re = re.compile(r"^delete_design_image_(\d+)$")
        for key in post_data:
            m = delete_key_re.match(key)
            if not m:
                continue
            try:
                img_pk = int(m.group(1))
                OrderItemDesignImage.objects.filter(
                    pk=img_pk, order_item=item
                ).delete()
            except ValueError:
                pass


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  ORDER SERVICE IMAGE HELPERS
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

class OrderServiceImageOps:
    """
    Helpers for saving / deleting OrderServiceImage rows.
    """

    @staticmethod
    def save_images(service, files_list):
        """Save multiple uploaded images for an OrderService."""
        from .models import OrderServiceImage

        for image in files_list:
            OrderServiceImage.objects.create(service=service, image=image)

    @staticmethod
    def delete_images(service, post_data):
        """Delete service images where POST contains delete_service_image_<pk>."""
        from .models import OrderServiceImage

        delete_key_re = re.compile(r"^delete_service_image_(\d+)$")
        for key in post_data:
            m = delete_key_re.match(key)
            if not m:
                continue
            try:
                img_pk = int(m.group(1))
                OrderServiceImage.objects.filter(
                    pk=img_pk, service=service
                ).delete()
            except ValueError:
                pass


# ── Module-level singletons for easy import ──
workflow_svc = WorkflowService()
order_svc = OrderOpsService()
order_item_svc = OrderItemService()
service_image_ops = OrderServiceImageOps()
