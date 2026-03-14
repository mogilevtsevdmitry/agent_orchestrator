"""Tests for policy-driven retries and replan on bucket starvation / approval rejection."""

from __future__ import annotations

import pytest

from libs.runtime.queue_policy import RunQueuePolicy, resolve_run_queue_policy


class TestRunQueuePolicyNewFields:
    def test_defaults(self) -> None:
        policy = RunQueuePolicy()
        assert policy.max_bucket_retries == 20
        assert policy.on_bucket_starvation == "wait"
        assert policy.on_approval_rejected == "block"

    def test_resolve_starvation_replan(self) -> None:
        config = {
            "queue_policy": {
                "max_bucket_retries": 5,
                "on_bucket_starvation": "replan",
            }
        }
        policy = resolve_run_queue_policy(config)
        assert policy.max_bucket_retries == 5
        assert policy.on_bucket_starvation == "replan"

    def test_resolve_starvation_fail(self) -> None:
        config = {"queue_policy": {"on_bucket_starvation": "fail"}}
        policy = resolve_run_queue_policy(config)
        assert policy.on_bucket_starvation == "fail"

    def test_resolve_rejection_replan(self) -> None:
        config = {"queue_policy": {"on_approval_rejected": "replan"}}
        policy = resolve_run_queue_policy(config)
        assert policy.on_approval_rejected == "replan"

    def test_resolve_rejection_fail(self) -> None:
        config = {"queue_policy": {"on_approval_rejected": "fail"}}
        policy = resolve_run_queue_policy(config)
        assert policy.on_approval_rejected == "fail"

    def test_invalid_starvation_value_defaults_to_wait(self) -> None:
        config = {"queue_policy": {"on_bucket_starvation": "explode"}}
        policy = resolve_run_queue_policy(config)
        assert policy.on_bucket_starvation == "wait"

    def test_invalid_rejection_value_defaults_to_block(self) -> None:
        config = {"queue_policy": {"on_approval_rejected": "explode"}}
        policy = resolve_run_queue_policy(config)
        assert policy.on_approval_rejected == "block"

    def test_max_bucket_retries_minimum_is_1(self) -> None:
        config = {"queue_policy": {"max_bucket_retries": 0}}
        policy = resolve_run_queue_policy(config)
        assert policy.max_bucket_retries == 1

    def test_no_config_uses_defaults(self) -> None:
        policy = resolve_run_queue_policy(None)
        assert policy.max_bucket_retries == 20
        assert policy.on_bucket_starvation == "wait"
        assert policy.on_approval_rejected == "block"


class TestApprovalRejectionPolicy:
    @pytest.mark.asyncio
    async def test_rejection_with_fail_policy_transitions_run(self, db_session) -> None:
        from libs.domain.db.models import ApprovalModel, RunModel
        from libs.domain.enums import ApprovalStatus, RunStatus

        run = RunModel(
            id="run-reject-fail",
            user_task="Task",
            status=RunStatus.PAUSED,
            blocked_reason="waiting for approval",
            config={
                "queue_policy": {
                    "on_approval_rejected": "fail",
                }
            },
        )
        approval = ApprovalModel(
            id="appr-1",
            step_id="step-1",
            run_id="run-reject-fail",
            approval_type="shell_access",
            request_payload={},
            status=ApprovalStatus.REJECTED,
            comment="Dangerous command",
        )
        db_session.add(run)
        db_session.add(approval)
        await db_session.commit()

        from apps.api.routers.approvals import _handle_rejection_policy

        await _handle_rejection_policy(approval=approval, db=db_session)
        await db_session.commit()
        await db_session.refresh(run)

        assert str(run.status) == RunStatus.FAILED
        assert "approval_rejected" in (run.error or "")
        assert run.blocked_reason is None

    @pytest.mark.asyncio
    async def test_rejection_with_replan_policy_sets_flag(self, db_session) -> None:
        from libs.domain.db.models import ApprovalModel, RunModel
        from libs.domain.enums import ApprovalStatus, RunStatus

        run = RunModel(
            id="run-reject-replan",
            user_task="Task",
            status=RunStatus.PAUSED,
            config={
                "queue_policy": {
                    "on_approval_rejected": "replan",
                }
            },
        )
        approval = ApprovalModel(
            id="appr-2",
            step_id="step-2",
            run_id="run-reject-replan",
            approval_type="file_write",
            request_payload={},
            status=ApprovalStatus.REJECTED,
            comment="Not allowed",
        )
        db_session.add(run)
        db_session.add(approval)
        await db_session.commit()

        from apps.api.routers.approvals import _handle_rejection_policy

        await _handle_rejection_policy(approval=approval, db=db_session)
        await db_session.commit()
        await db_session.refresh(run)

        assert str(run.status) == RunStatus.FAILED
        config = run.config if isinstance(run.config, dict) else {}
        assert config.get("__rejection_replan__") is True

    @pytest.mark.asyncio
    async def test_rejection_with_block_policy_keeps_paused(self, db_session) -> None:
        from libs.domain.db.models import ApprovalModel, RunModel
        from libs.domain.enums import ApprovalStatus, RunStatus

        run = RunModel(
            id="run-reject-block",
            user_task="Task",
            status=RunStatus.PAUSED,
            config={
                "queue_policy": {
                    "on_approval_rejected": "block",
                }
            },
        )
        approval = ApprovalModel(
            id="appr-3",
            step_id="step-3",
            run_id="run-reject-block",
            approval_type="shell_access",
            request_payload={},
            status=ApprovalStatus.REJECTED,
            comment="Nope",
        )
        db_session.add(run)
        db_session.add(approval)
        await db_session.commit()

        from apps.api.routers.approvals import _handle_rejection_policy

        await _handle_rejection_policy(approval=approval, db=db_session)
        await db_session.commit()
        await db_session.refresh(run)

        assert str(run.status) == RunStatus.PAUSED


class TestPolicyDrivenReplanTrigger:
    @pytest.mark.asyncio
    async def test_starvation_replan_creates_replan_item(self, db_session) -> None:
        from libs.domain.db.models import RunModel, WorkItemModel

        root = WorkItemModel(
            id="wi-root",
            title="Root program",
            description="",
            kind="program",
            status="in_progress",
            root_work_item_id="wi-root",
            metadata_json={
                "orchestration": {
                    "on_bucket_starvation": "replan",
                    "agent": "dev",
                }
            },
        )
        child = WorkItemModel(
            id="wi-child",
            title="Child task",
            description="",
            kind="task",
            status="failed",
            parent_work_item_id="wi-root",
            root_work_item_id="wi-root",
            run_id="run-starved",
        )
        starved_run = RunModel(
            id="run-starved",
            user_task="Child task",
            status="failed",
            error="bucket_starvation: exhausted 5 attempts",
            config={"__starvation_replan__": True},
        )
        db_session.add_all([root, child, starved_run])
        await db_session.commit()

        from apps.api.routers.work_items import _ensure_replan_work_item

        replan = await _ensure_replan_work_item(
            root_item=root,
            items=[root, child],
            db=db_session,
        )

        assert replan is not None
        assert replan.kind == "replan"
        metadata = replan.metadata_json if isinstance(replan.metadata_json, dict) else {}
        assert "bucket_starvation" in metadata.get("replan_trigger", [])

    @pytest.mark.asyncio
    async def test_rejection_replan_creates_replan_item(self, db_session) -> None:
        from libs.domain.db.models import RunModel, WorkItemModel

        root = WorkItemModel(
            id="wi-root-rej",
            title="Root program",
            description="",
            kind="program",
            status="in_progress",
            root_work_item_id="wi-root-rej",
            metadata_json={
                "orchestration": {
                    "on_approval_rejected": "replan",
                    "agent": "dev",
                }
            },
        )
        child = WorkItemModel(
            id="wi-child-rej",
            title="Child task",
            description="",
            kind="task",
            status="failed",
            parent_work_item_id="wi-root-rej",
            root_work_item_id="wi-root-rej",
            run_id="run-rejected",
        )
        rejected_run = RunModel(
            id="run-rejected",
            user_task="Child task",
            status="failed",
            error="approval_rejected: dangerous",
            config={"__rejection_replan__": True},
        )
        db_session.add_all([root, child, rejected_run])
        await db_session.commit()

        from apps.api.routers.work_items import _ensure_replan_work_item

        replan = await _ensure_replan_work_item(
            root_item=root,
            items=[root, child],
            db=db_session,
        )

        assert replan is not None
        assert replan.kind == "replan"
        metadata = replan.metadata_json if isinstance(replan.metadata_json, dict) else {}
        assert "approval_rejected" in metadata.get("replan_trigger", [])

    @pytest.mark.asyncio
    async def test_no_replan_without_policy_flags(self, db_session) -> None:
        """Without auto_replan_on_failed and without policy replan flags, no replan is created."""
        from libs.domain.db.models import RunModel, WorkItemModel

        root = WorkItemModel(
            id="wi-root-nope",
            title="Root program",
            description="",
            kind="program",
            status="in_progress",
            root_work_item_id="wi-root-nope",
            metadata_json={"orchestration": {"agent": "dev"}},
        )
        child = WorkItemModel(
            id="wi-child-nope",
            title="Child task",
            description="",
            kind="task",
            status="failed",
            parent_work_item_id="wi-root-nope",
            root_work_item_id="wi-root-nope",
            run_id="run-plain-fail",
        )
        plain_run = RunModel(
            id="run-plain-fail",
            user_task="Child task",
            status="failed",
            error="some_error",
            config={},
        )
        db_session.add_all([root, child, plain_run])
        await db_session.commit()

        from apps.api.routers.work_items import _ensure_replan_work_item

        replan = await _ensure_replan_work_item(
            root_item=root,
            items=[root, child],
            db=db_session,
        )

        assert replan is None

    @pytest.mark.asyncio
    async def test_auto_replan_on_failed_still_works(self, db_session) -> None:
        """Standard auto_replan_on_failed continues to work as before."""
        from libs.domain.db.models import RunModel, WorkItemModel

        root = WorkItemModel(
            id="wi-root-auto",
            title="Root program",
            description="",
            kind="program",
            status="in_progress",
            root_work_item_id="wi-root-auto",
            metadata_json={
                "orchestration": {
                    "auto_replan_on_failed": True,
                    "agent": "dev",
                }
            },
        )
        child = WorkItemModel(
            id="wi-child-auto",
            title="Child task",
            description="",
            kind="task",
            status="failed",
            parent_work_item_id="wi-root-auto",
            root_work_item_id="wi-root-auto",
            run_id="run-normal-fail",
        )
        normal_run = RunModel(
            id="run-normal-fail",
            user_task="Child task",
            status="failed",
            error="runtime_error",
            config={},
        )
        db_session.add_all([root, child, normal_run])
        await db_session.commit()

        from apps.api.routers.work_items import _ensure_replan_work_item

        replan = await _ensure_replan_work_item(
            root_item=root,
            items=[root, child],
            db=db_session,
        )

        assert replan is not None
        assert replan.kind == "replan"
        metadata = replan.metadata_json if isinstance(replan.metadata_json, dict) else {}
        assert "replan_trigger" not in metadata
