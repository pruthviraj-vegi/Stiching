"""
Tests for the order app.
"""

from django.test import TestCase
from django.contrib.auth import get_user_model
from customer.models import Customer
from garment.models import GarmentType
from order.models import Order, OrderItem, Stage, Workflow, DesignWork
from order.services import order_item_svc, order_svc

User = get_user_model()


class WorkflowStageAdjustmentTestCase(TestCase):
    """Test suite for workflow stage transitions on order items."""

    def setUp(self):
        super().setUp()
        self.user = User.objects.create_user(
            first_name="Admin",
            phone_number="1234567890",
            password="testpassword",
            is_staff=True,
            is_superuser=True,
        )
        self.customer = Customer.objects.create(
            name="John Doe",
            phone_number="9876543210",
            created_by=self.user,
        )
        self.garment_type = GarmentType.objects.create(
            name="Blouse",
        )
        self.order = Order.objects.create(
            customer=self.customer,
            created_by=self.user,
        )
        self.item = OrderItem.objects.create(
            order=self.order,
            garment_type=self.garment_type,
            price=500.00,
        )
        # Set up workflows
        order_item_svc.initialize_workflow(self.item)

    def test_direct_flow_init_and_confirm(self):
        """Test that a new item starts at Pending and goes to Cutting on confirm."""
        self.assertEqual(self.item.workflow.name, "Direct Flow")
        self.assertEqual(self.item.current_stage.name, "Pending")
        self.assertEqual(self.order.status, Order.Status.DRAFT)

        # Confirm order
        order_svc.confirm(self.order)
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stage.name, "Cutting")

    def test_change_mode_confirmed_order(self):
        """Test changing workflow/design mode of a confirmed order item."""
        # Confirm order first
        order_svc.confirm(self.order)
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stage.name, "Cutting")
        self.assertEqual(self.item.workflow.name, "Direct Flow")

        # 1. Enable Maggam Work
        cleaned_maggam = {
            "has_design_work": True,
            "design_work_type": "maggam",
            "design_amount": 200.00,
        }
        order_item_svc.save_design_work(self.item, cleaned_maggam, is_update=True)
        self.item.refresh_from_db()

        self.assertEqual(self.item.workflow.name, "Maggam Flow")
        self.assertEqual(self.item.current_stage.name, "Maggam Work")
        self.assertTrue(DesignWork.objects.filter(order_item=self.item, work_type="maggam").exists())

        # 2. Switch to Machine Work
        cleaned_machine = {
            "has_design_work": True,
            "design_work_type": "machine",
            "design_amount": 150.00,
        }
        order_item_svc.save_design_work(self.item, cleaned_machine, is_update=True)
        self.item.refresh_from_db()

        self.assertEqual(self.item.workflow.name, "Machine Flow")
        self.assertEqual(self.item.current_stage.name, "Machine Work")
        self.assertTrue(DesignWork.objects.filter(order_item=self.item, work_type="machine").exists())

        # 3. Disable Design Work (remove it)
        cleaned_remove = {
            "has_design_work": False,
        }
        order_item_svc.save_design_work(self.item, cleaned_remove, is_update=True)
        self.item.refresh_from_db()

        self.assertEqual(self.item.workflow.name, "Direct Flow")
        self.assertEqual(self.item.current_stage.name, "Cutting")
        self.assertFalse(DesignWork.objects.filter(order_item=self.item).exists())

    def test_design_work_non_editable_after_completion(self):
        """Test that design work cannot be edited or removed after the design/cutting stage is completed."""
        from django.urls import reverse
        from order.services import workflow_svc

        # 1. Enable Maggam Work while order is in DRAFT
        cleaned_maggam = {
            "has_design_work": True,
            "design_work_type": "maggam",
            "design_amount": 200.00,
        }
        order_item_svc.save_design_work(self.item, cleaned_maggam, is_update=True)
        
        # Confirm order
        order_svc.confirm(self.order)
        self.item.refresh_from_db()
        self.assertEqual(self.item.workflow.name, "Maggam Flow")
        self.assertEqual(self.item.current_stage.name, "Maggam Work")
        self.assertTrue(self.item.can_edit_design_work)

        # 2. Promote to Cutting (completes Maggam Work stage)
        workflow_svc.promote_stage(self.item)
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stage.name, "Cutting")
        self.assertFalse(self.item.can_edit_design_work)

        # 3. Try to post to the design work view when it is non-editable
        self.client.force_login(self.user)
        url = reverse("order:item_design_work", args=[self.order.pk, self.item.pk])
        response = self.client.post(url, {
            "has_design_work": "on",
            "design_work_type": "machine",
            "design_amount": "150.00",
        })
        self.assertEqual(response.status_code, 403)

