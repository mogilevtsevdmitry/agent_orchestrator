"""Integration tests for work item and run tree APIs."""

from __future__ import annotations

import uuid

import pytest

from libs.domain.db.models import RunModel, WorkItemModel, WorkspaceModel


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
