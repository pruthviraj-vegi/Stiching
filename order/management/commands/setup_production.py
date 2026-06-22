"""
Management command to seed production data — Groups, Stages, and Workflows.

Usage:
    python manage.py setup_production                  # Create everything
    python manage.py setup_production --groups          # Only create groups
    python manage.py setup_production --stages          # Only create stages
    python manage.py setup_production --workflows       # Only create workflows
    python manage.py setup_production --groups --stages # Create groups + stages

All operations use get_or_create so they're idempotent — safe to run multiple times.
"""

from django.core.management.base import BaseCommand, CommandError
from django.contrib.auth.models import Group
from django.db import transaction

from order.models import Stage, Workflow, WorkflowStage


# ── Seed data definitions ──

GROUPS = [
    {"name": "cutting_masters"},
    {"name": "stitching_masters"},
    {"name": "maggam_masters"},
    {"name": "machine_masters"},
    {"name": "service_workers"},
]

STAGES = [
    {"name": "Pending",    "order": 0, "role_name": None},
    {"name": "Maggam Work",  "order": 1, "role_name": "maggam_masters"},
    {"name": "Machine Work", "order": 2, "role_name": "machine_masters"},
    {"name": "Cutting",    "order": 3, "role_name": "cutting_masters"},
    {"name": "Stitching",  "order": 4, "role_name": "stitching_masters"},
    {"name": "Ready",      "order": 5, "role_name": None},
    {"name": "Delivered",  "order": 6, "role_name": None},
]

WORKFLOWS = {
    "Direct Flow": [
        "Pending", "Cutting", "Stitching", "Ready", "Delivered",
    ],
    "Maggam Flow": [
        "Pending", "Maggam Work", "Cutting", "Stitching", "Ready", "Delivered",
    ],
    "Machine Flow": [
        "Pending", "Machine Work", "Cutting", "Stitching", "Ready", "Delivered",
    ],
}


class Command(BaseCommand):
    """Management command to seed production Stages, Workflows, and Groups."""

    help = "Seed production data: Groups, Stages, and Workflows."

    def add_arguments(self, parser):
        parser.add_argument(
            "--groups",
            action="store_true",
            help="Only create/auth Groups (roles).",
        )
        parser.add_argument(
            "--stages",
            action="store_true",
            help="Only create production Stages.",
        )
        parser.add_argument(
            "--workflows",
            action="store_true",
            help="Only create Workflows with their Stage sequences.",
        )

    def _info(self, msg):
        """Write an informational message to stdout."""
        self.stdout.write(self.style.NOTICE(msg))

    def _success(self, msg):
        """Write a success message to stdout."""
        self.stdout.write(self.style.SUCCESS(msg))

    def _warn(self, msg):
        """Write a warning message to stdout."""
        self.stdout.write(self.style.WARNING(msg))

    def _create_groups(self):
        """Create production role groups if they don't exist."""
        created = 0
        existing = 0
        self._info("\n── Groups ──")
        for g in GROUPS:
            obj, is_new = Group.objects.get_or_create(name=g["name"])
            if is_new:
                self._success(f"  ✚ Created group: {g['name']}")
                created += 1
            else:
                self._warn(f"  ✓ Already exists: {g['name']}")
                existing += 1
        self._info(f"  Groups: {created} created, {existing} existing\n")
        return created, existing

    def _create_stages(self):
        """Create production stages linked to their role groups."""
        created = 0
        existing = 0
        self._info("── Stages ──")
        for s in STAGES:
            role = None
            if s["role_name"]:
                try:
                    role = Group.objects.get(name=s["role_name"])
                except Group.DoesNotExist:
                    self._warn(f"  ⚠ Group '{s['role_name']}' not found — "
                               f"skipping stage '{s['name']}'")
                    continue
            obj, is_new = Stage.objects.get_or_create(
                name=s["name"],
                defaults={"order": s["order"], "role": role},
            )
            if is_new:
                self._success(f"  ✚ Created stage: {s['name']} (order={s['order']})")
                created += 1
            else:
                self._warn(f"  ✓ Already exists: {s['name']}")
                existing += 1
        self._info(f"  Stages: {created} created, {existing} existing\n")
        return created, existing

    def _create_workflows(self):
        """Create workflows and link their ordered stages."""
        created_wf = 0
        existing_wf = 0
        created_ws = 0
        existing_ws = 0
        self._info("── Workflows ──")

        for wf_name, stage_names in WORKFLOWS.items():
            wf, is_new_wf = Workflow.objects.get_or_create(name=wf_name)
            if is_new_wf:
                self._success(f"  ✚ Created workflow: {wf_name}")
                created_wf += 1
            else:
                self._warn(f"  ✓ Already exists: {wf_name}")
                existing_wf += 1

            for order, stage_name in enumerate(stage_names, start=1):
                try:
                    stage = Stage.objects.get(name=stage_name)
                except Stage.DoesNotExist:
                    self._warn(f"  ⚠ Stage '{stage_name}' not found — "
                               f"skipping in workflow '{wf_name}'")
                    continue

                _, is_new_ws = WorkflowStage.objects.get_or_create(
                    workflow=wf,
                    stage=stage,
                    defaults={"order": order},
                )
                if is_new_ws:
                    created_ws += 1
                else:
                    existing_ws += 1

        self._info(
            f"  Workflows: {created_wf} created, {existing_wf} existing\n"
            f"  WorkflowStages: {created_ws} created, {existing_ws} existing\n"
        )
        return created_wf, existing_wf, created_ws, existing_ws

    @transaction.atomic
    def handle(self, *args, **options):
        """Entry point — determines which seed operations to run."""
        run_groups = options.get("groups", False)
        run_stages = options.get("stages", False)
        run_workflows = options.get("workflows", False)

        # If no specific flag given, run everything
        run_all = not (run_groups or run_stages or run_workflows)

        if run_all:
            run_groups = run_stages = run_workflows = True

        self._info("=== Setup Production Data ===\n")

        if run_groups:
            self._create_groups()

        if run_stages:
            self._create_stages()

        if run_workflows:
            self._create_workflows()

        self._success("✓ Setup complete.")
