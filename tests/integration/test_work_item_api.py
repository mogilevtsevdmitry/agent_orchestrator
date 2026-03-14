"""Integration tests for work item and run tree APIs."""

from __future__ import annotations

import uuid

import pytest

from libs.domain.db.models import PermissionProfileModel, RunModel, WorkItemModel, WorkspaceModel
from libs.registry.service import AgentRegistryService


def _override_db(db_session):
    from apps.api.dependencies import get_db
    from apps.api.main import app

    async def override():
        yield db_session

    app.dependency_overrides[get_db] = override


async def _seed_workspace(db_session, workspace_id: str = "ws-1") -> str:
    db_session.add(
        WorkspaceModel(
            id=workspace_id,
            name=f"Workspace {workspace_id}",
            slug=f"workspace-{workspace_id}",
            root_directory="/tmp/workspace",
            agents_directory="/tmp/workspace/agents",
            documents_directory="/tmp/workspace/docs",
            artifacts_directory="/tmp/workspace/artifacts",
            logs_directory="/tmp/workspace/logs",
        )
    )
    await db_session.commit()
    return workspace_id


async def _seed_run_tree(db_session, workspace_id: str) -> tuple[str, str, str]:
    parent_id = str(uuid.uuid4())
    child_id = str(uuid.uuid4())
    grandchild_id = str(uuid.uuid4())
    db_session.add(
        RunModel(
            id=parent_id,
            user_task="Root run",
            status="running",
            workspace_id=workspace_id,
            root_run_id=parent_id,
        )
    )
    db_session.add(
        RunModel(
            id=child_id,
            user_task="Child run",
            status="completed",
            workspace_id=workspace_id,
            parent_run_id=parent_id,
            root_run_id=parent_id,
        )
    )
    db_session.add(
        RunModel(
            id=grandchild_id,
            user_task="Grandchild run",
            status="failed",
            workspace_id=workspace_id,
            parent_run_id=child_id,
            root_run_id=parent_id,
        )
    )
    await db_session.commit()
    return parent_id, child_id, grandchild_id


async def _seed_agent(db_session, name: str = "Frontend Developer") -> str:
    svc = AgentRegistryService(db_session)
    agent = await svc.create(
        name=name,
        model_name="gpt-4o-mini",
        temperature=0.3,
        max_tokens=4096,
        enabled=True,
        workspace_id=None,
    )
    return agent.name


@pytest.mark.asyncio
class TestWorkItemApi:
    async def test_create_and_tree(self, api_client, db_session):
        _override_db(db_session)
        workspace_id = await _seed_workspace(db_session)
        root_run_id, child_run_id, _ = await _seed_run_tree(db_session, workspace_id)

        root_resp = await api_client.post(
            "/api/v1/work-items",
            json={
                "title": "Platform program",
                "kind": "program",
                "workspace_id": workspace_id,
                "run_id": root_run_id,
                "metadata": {"owner": "system"},
            },
        )
        assert root_resp.status_code == 201
        root_item = root_resp.json()

        child_resp = await api_client.post(
            "/api/v1/work-items",
            json={
                "title": "Delivery epic",
                "kind": "epic",
                "status": "in_progress",
                "parent_work_item_id": root_item["id"],
                "run_id": child_run_id,
                "depends_on": ["architecture-approved"],
            },
        )
        assert child_resp.status_code == 201
        child_item = child_resp.json()
        assert child_item["root_work_item_id"] == root_item["id"]

        leaf_resp = await api_client.post(
            "/api/v1/work-items",
            json={
                "title": "Implement subtree status",
                "parent_work_item_id": child_item["id"],
                "status": "ready",
            },
        )
        assert leaf_resp.status_code == 201

        tree_resp = await api_client.get(f"/api/v1/work-items/{root_item['id']}/tree")
        assert tree_resp.status_code == 200
        tree = tree_resp.json()
        assert tree["summary"]["total_items"] == 3
        assert tree["summary"]["leaf_items"] == 1
        assert tree["summary"]["linked_runs"] == 2
        assert tree["summary"]["statuses"]["in_progress"] == 1
        assert tree["root"]["children"][0]["children"][0]["title"] == "Implement subtree status"

        children_resp = await api_client.get(f"/api/v1/work-items/{root_item['id']}/children")
        assert children_resp.status_code == 200
        assert len(children_resp.json()) == 1

    async def test_patch_work_item(self, api_client, db_session):
        _override_db(db_session)
        workspace_id = await _seed_workspace(db_session, "ws-2")
        root_run_id, _, _ = await _seed_run_tree(db_session, workspace_id)
        item_id = str(uuid.uuid4())
        db_session.add(
            WorkItemModel(
                id=item_id,
                workspace_id=workspace_id,
                root_work_item_id=item_id,
                title="Initial task",
                status="pending",
            )
        )
        await db_session.commit()

        resp = await api_client.patch(
            f"/api/v1/work-items/{item_id}",
            json={
                "status": "blocked",
                "run_id": root_run_id,
                "metadata": {"reason": "awaiting review"},
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "blocked"
        assert data["run_id"] == root_run_id
        assert data["metadata"]["reason"] == "awaiting review"

    async def test_run_tree_summary(self, api_client, db_session):
        _override_db(db_session)
        workspace_id = await _seed_workspace(db_session, "ws-3")
        root_run_id, child_run_id, grandchild_id = await _seed_run_tree(db_session, workspace_id)

        resp = await api_client.get(f"/api/v1/runs/{root_run_id}/tree")
        assert resp.status_code == 200
        data = resp.json()
        assert data["summary"]["total_runs"] == 3
        assert data["summary"]["leaf_runs"] == 1
        assert data["summary"]["max_depth"] == 2
        assert data["summary"]["statuses"]["running"] == 1
        assert data["root"]["children"][0]["id"] == child_run_id
        assert data["root"]["children"][0]["children"][0]["id"] == grandchild_id

    async def test_work_item_orchestration_fan_out_and_sync(self, api_client, db_session):
        _override_db(db_session)
        workspace_id = await _seed_workspace(db_session, "ws-4")
        root_run_id, _, _ = await _seed_run_tree(db_session, workspace_id)
        await _seed_agent(db_session, "Frontend Developer")

        root_item_id = str(uuid.uuid4())
        epic_id = str(uuid.uuid4())
        task_a_id = str(uuid.uuid4())
        task_b_id = str(uuid.uuid4())
        db_session.add(
            WorkItemModel(
                id=root_item_id,
                workspace_id=workspace_id,
                root_work_item_id=root_item_id,
                run_id=root_run_id,
                title="Program",
                kind="program",
                status="pending",
                metadata_json={"orchestration": {"execution_mode": "direct", "agent": "Frontend Developer"}},
            )
        )
        db_session.add(
            WorkItemModel(
                id=epic_id,
                workspace_id=workspace_id,
                parent_work_item_id=root_item_id,
                root_work_item_id=root_item_id,
                title="Epic",
                kind="epic",
                status="pending",
            )
        )
        db_session.add(
            WorkItemModel(
                id=task_a_id,
                workspace_id=workspace_id,
                parent_work_item_id=epic_id,
                root_work_item_id=root_item_id,
                title="Task A",
                kind="task",
                status="pending",
            )
        )
        db_session.add(
            WorkItemModel(
                id=task_b_id,
                workspace_id=workspace_id,
                parent_work_item_id=epic_id,
                root_work_item_id=root_item_id,
                title="Task B",
                kind="task",
                status="pending",
                depends_on_json=[task_a_id],
            )
        )
        await db_session.commit()

        summary_resp = await api_client.get(f"/api/v1/work-items/{root_item_id}/orchestration")
        assert summary_resp.status_code == 200
        summary = summary_resp.json()
        assert summary["runnable_leaf_items"] == 1
        assert summary["linked_runs"] == 1

        orchestrate_resp = await api_client.post(f"/api/v1/work-items/{root_item_id}/orchestrate", json={})
        assert orchestrate_resp.status_code == 200
        orchestration = orchestrate_resp.json()
        assert len(orchestration["spawned_runs"]) == 1
        spawned_run = orchestration["spawned_runs"][0]
        assert spawned_run["work_item_id"] == task_a_id
        assert spawned_run["parent_run_id"] == root_run_id
        assert spawned_run["status"] == "ready"

        task_a = await db_session.get(WorkItemModel, task_a_id)
        assert task_a is not None
        assert task_a.run_id == spawned_run["run_id"]

        run = await db_session.get(RunModel, spawned_run["run_id"])
        assert run is not None
        run.status = "completed"
        await db_session.commit()

        sync_resp = await api_client.post(f"/api/v1/work-items/{root_item_id}/sync-status")
        assert sync_resp.status_code == 200
        synced = sync_resp.json()
        assert synced["runnable_leaf_items"] == 1
        assert synced["run_statuses"]["completed"] >= 1

        second_orchestration_resp = await api_client.post(f"/api/v1/work-items/{root_item_id}/orchestrate", json={})
        assert second_orchestration_resp.status_code == 200
        second = second_orchestration_resp.json()
        assert len(second["spawned_runs"]) == 1
        assert second["spawned_runs"][0]["work_item_id"] == task_b_id
        assert second["spawned_runs"][0]["parent_run_id"] == root_run_id

    async def test_orchestration_enforces_concurrency_quality_gates_and_auto_replan(self, api_client, db_session):
        _override_db(db_session)
        workspace_id = await _seed_workspace(db_session, "ws-5")
        root_run_id, _, _ = await _seed_run_tree(db_session, workspace_id)
        await _seed_agent(db_session, "Frontend Developer")
        permission_profile_id = str(uuid.uuid4())
        db_session.add(
            PermissionProfileModel(
                id=permission_profile_id,
                name="Sub-run Strict",
                slug=f"sub-run-strict-{uuid.uuid4().hex[:6]}",
                file_read_scope="workspace_only",
                file_write_scope="allowed_dirs",
                allowed_directories_json=[],
                network_access_mode="whitelist_only",
                allowed_domains_json=["api.github.com"],
                shell_access=False,
                tool_access_mode="none",
                allowed_tools_json=[],
                requires_approval_for_write=True,
                requires_approval_for_network=True,
                enabled=True,
            )
        )
        root_item_id = str(uuid.uuid4())
        task_a_id = str(uuid.uuid4())
        task_b_id = str(uuid.uuid4())
        task_c_id = str(uuid.uuid4())
        external_run_id = str(uuid.uuid4())
        db_session.add(
            WorkItemModel(
                id=root_item_id,
                workspace_id=workspace_id,
                root_work_item_id=root_item_id,
                run_id=root_run_id,
                title="Program",
                kind="program",
                status="pending",
                metadata_json={
                    "orchestration": {
                        "execution_mode": "direct",
                        "agent": "Frontend Developer",
                        "concurrency_limit": 1,
                        "permission_profile_id": permission_profile_id,
                        "quality_gates": {"enabled": True, "min_output_chars": 10},
                        "auto_replan_on_failed": True,
                    }
                },
            )
        )
        for item_id, title in ((task_a_id, "Task A"), (task_b_id, "Task B")):
            db_session.add(
                WorkItemModel(
                    id=item_id,
                    workspace_id=workspace_id,
                    parent_work_item_id=root_item_id,
                    root_work_item_id=root_item_id,
                    title=title,
                    kind="task",
                    status="pending",
                )
            )
        db_session.add(
            WorkItemModel(
                id=task_c_id,
                workspace_id=workspace_id,
                parent_work_item_id=root_item_id,
                root_work_item_id=root_item_id,
                title="Externally linked run",
                kind="task",
                status="pending",
                run_id=external_run_id,
            )
        )
        db_session.add(
            RunModel(
                id=external_run_id,
                user_task="External",
                status="completed",
                workspace_id=workspace_id,
                root_run_id=external_run_id,
                config={},
            )
        )
        await db_session.commit()

        first = await api_client.post(f"/api/v1/work-items/{root_item_id}/orchestrate", json={})
        assert first.status_code == 200
        first_data = first.json()
        assert first_data["concurrency_limit"] == 1
        assert first_data["active_runs"] == 1
        assert len(first_data["spawned_runs"]) == 1
        spawned_run_id = first_data["spawned_runs"][0]["run_id"]

        spawned_run = await db_session.get(RunModel, spawned_run_id)
        assert spawned_run is not None
        assert spawned_run.config["permission_profile_id"] == permission_profile_id
        assert spawned_run.config["quality_gates"]["enabled"] is True
        assert spawned_run.config["queue_policy"]["bucket"] == f"work-item:{root_item_id}"
        assert spawned_run.config["queue_policy"]["concurrency_limit"] == 1
        assert spawned_run.config["queue_policy"]["auto_resume_on_approval"] is True

        summary = await api_client.get(f"/api/v1/work-items/{root_item_id}/orchestration")
        assert summary.status_code == 200
        summary_data = summary.json()
        assert summary_data["quality_gates_required"] is True
        assert summary_data["permission_profile_id"] == permission_profile_id
        assert summary_data["work_item_statuses"]["blocked"] >= 1

        spawned_run.status = "failed"
        await db_session.commit()

        sync = await api_client.post(f"/api/v1/work-items/{root_item_id}/sync-status")
        assert sync.status_code == 200
        sync_data = sync.json()
        assert sync_data["auto_replan_enabled"] is True
        assert sync_data["replan_work_item_id"] is not None

        replan_item = await db_session.get(WorkItemModel, sync_data["replan_work_item_id"])
        assert replan_item is not None
        assert replan_item.kind == "replan"
        assert replan_item.status == "ready"
