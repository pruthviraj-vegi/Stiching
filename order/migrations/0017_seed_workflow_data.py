"""
Data migration to seed initial Stages, Groups, Workflows, and WorkflowStages.
Also migrates existing user boolean flags to Group memberships.
"""

from django.db import migrations


def seed_data(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Stage = apps.get_model("order", "Stage")
    Workflow = apps.get_model("order", "Workflow")
    WorkflowStage = apps.get_model("order", "WorkflowStage")

    # ── Create Groups (roles) ──
    cutting_group, _ = Group.objects.get_or_create(name="cutting_masters")
    stitching_group, _ = Group.objects.get_or_create(name="stitching_masters")
    maggam_group, _ = Group.objects.get_or_create(name="maggam_masters")
    machine_group, _ = Group.objects.get_or_create(name="machine_masters")
    service_group, _ = Group.objects.get_or_create(name="service_workers")

    # ── Create Stages ──
    pending = Stage.objects.create(name="Pending", order=0, role=None)
    maggam = Stage.objects.create(name="Maggam Work", order=1, role=maggam_group)
    machine = Stage.objects.create(name="Machine Work", order=2, role=machine_group)
    cutting = Stage.objects.create(name="Cutting", order=3, role=cutting_group)
    stitching = Stage.objects.create(name="Stitching", order=4, role=stitching_group)
    ready = Stage.objects.create(name="Ready", order=5, role=None)
    delivered = Stage.objects.create(name="Delivered", order=6, role=None)

    # ── Create Workflows ──
    direct_flow = Workflow.objects.create(name="Direct Flow")
    maggam_flow = Workflow.objects.create(name="Maggam Flow")
    machine_flow = Workflow.objects.create(name="Machine Flow")

    # ── Direct Flow: Pending → Cutting → Stitching → Ready → Delivered ──
    WorkflowStage.objects.create(workflow=direct_flow, stage=pending, order=1)
    WorkflowStage.objects.create(workflow=direct_flow, stage=cutting, order=2)
    WorkflowStage.objects.create(workflow=direct_flow, stage=stitching, order=3)
    WorkflowStage.objects.create(workflow=direct_flow, stage=ready, order=4)
    WorkflowStage.objects.create(workflow=direct_flow, stage=delivered, order=5)

    # ── Maggam Flow: Pending → Maggam Work → Cutting → Stitching → Ready → Delivered ──
    WorkflowStage.objects.create(workflow=maggam_flow, stage=pending, order=1)
    WorkflowStage.objects.create(workflow=maggam_flow, stage=maggam, order=2)
    WorkflowStage.objects.create(workflow=maggam_flow, stage=cutting, order=3)
    WorkflowStage.objects.create(workflow=maggam_flow, stage=stitching, order=4)
    WorkflowStage.objects.create(workflow=maggam_flow, stage=ready, order=5)
    WorkflowStage.objects.create(workflow=maggam_flow, stage=delivered, order=6)

    # ── Machine Flow: Pending → Machine Work → Cutting → Stitching → Ready → Delivered ──
    WorkflowStage.objects.create(workflow=machine_flow, stage=pending, order=1)
    WorkflowStage.objects.create(workflow=machine_flow, stage=machine, order=2)
    WorkflowStage.objects.create(workflow=machine_flow, stage=cutting, order=3)
    WorkflowStage.objects.create(workflow=machine_flow, stage=stitching, order=4)
    WorkflowStage.objects.create(workflow=machine_flow, stage=ready, order=5)
    WorkflowStage.objects.create(workflow=machine_flow, stage=delivered, order=6)

    # ── Migrate existing user boolean flags to Groups ──
    CustomUser = apps.get_model("user", "CustomUser")
    for user in CustomUser.objects.all():
        if getattr(user, "can_do_cutting", False):
            user.groups.add(cutting_group)
        if getattr(user, "can_do_stitching", False):
            user.groups.add(stitching_group)
        if getattr(user, "can_do_maggam", False):
            user.groups.add(maggam_group)
        if getattr(user, "can_do_machine", False):
            user.groups.add(machine_group)
        if getattr(user, "can_do_services", False):
            user.groups.add(service_group)


def reverse_data(apps, schema_editor):
    """Reverse migration — remove seeded data."""
    Stage = apps.get_model("order", "Stage")
    Workflow = apps.get_model("order", "Workflow")
    Group = apps.get_model("auth", "Group")

    Workflow.objects.filter(name__in=["Direct Flow", "Maggam Flow", "Machine Flow"]).delete()
    Stage.objects.filter(name__in=[
        "Pending", "Maggam Work", "Machine Work", "Cutting",
        "Stitching", "Ready", "Delivered",
    ]).delete()
    Group.objects.filter(name__in=[
        "cutting_masters", "stitching_masters", "maggam_masters",
        "machine_masters", "service_workers",
    ]).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("order", "0016_workflow_stage_orderitemstagehistory_and_more"),
        ("user", "0001_initial"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [
        migrations.RunPython(seed_data, reverse_data),
    ]
