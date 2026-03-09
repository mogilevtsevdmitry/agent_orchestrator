"""Tests for WorkspaceService — CRUD, validation, set_default."""

from __future__ import annotations

import os
import tempfile

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from libs.domain.enums import WorkspaceStatus
from libs.workspace.service import WorkspaceService, _slugify

# db_session fixture is provided by tests/conftest.py


@pytest.fixture
def tmp_workspace_dirs():
    """Create temporary directory structure for workspace testing."""
    with tempfile.TemporaryDirectory() as root:
        agents_dir = os.path.join(root, "agents")
        docs_dir = os.path.join(root, "documents")
        artifacts_dir = os.path.join(root, "artifacts")
        logs_dir = os.path.join(root, "logs")
        os.makedirs(agents_dir)
        os.makedirs(docs_dir)
        os.makedirs(artifacts_dir)
        os.makedirs(logs_dir)
        yield {
            "root": root,
            "agents": agents_dir,
            "documents": docs_dir,
            "artifacts": artifacts_dir,
            "logs": logs_dir,
        }


# ── Slugify ───────────────────────────────────────────


class TestSlugify:
    def test_simple(self) -> None:
        assert _slugify("My Workspace") == "my-workspace"

    def test_special_chars(self) -> None:
        assert _slugify("Hello, World!") == "hello-world"

    def test_underscores(self) -> None:
        assert _slugify("some_name") == "some-name"

    def test_multiple_spaces(self) -> None:
        assert _slugify("  lots   of   spaces  ") == "lots-of-spaces"

    def test_already_slug(self) -> None:
        assert _slugify("already-slug") == "already-slug"


# ── Create ────────────────────────────────────────────


class TestWorkspaceCreate:
    @pytest.mark.asyncio
    async def test_create_workspace(self, db_session: AsyncSession, tmp_workspace_dirs: dict) -> None:
        svc = WorkspaceService(db_session)
        ws = await svc.create(
            name="Test Workspace",
            root_directory=tmp_workspace_dirs["root"],
            agents_directory=tmp_workspace_dirs["agents"],
            description="A test workspace",
        )
        assert ws.id
        assert ws.name == "Test Workspace"
        assert ws.slug == "test-workspace"
        assert ws.description == "A test workspace"
        assert ws.status == WorkspaceStatus.ACTIVE
        assert ws.is_default is False
        assert ws.created_at is not None

    @pytest.mark.asyncio
    async def test_create_default_workspace(self, db_session: AsyncSession, tmp_workspace_dirs: dict) -> None:
        svc = WorkspaceService(db_session)
        ws = await svc.create(
            name="Default WS",
            root_directory=tmp_workspace_dirs["root"],
            agents_directory=tmp_workspace_dirs["agents"],
            is_default=True,
        )
        assert ws.is_default is True

    @pytest.mark.asyncio
    async def test_create_with_all_dirs(self, db_session: AsyncSession, tmp_workspace_dirs: dict) -> None:
        svc = WorkspaceService(db_session)
        ws = await svc.create(
            name="Full WS",
            root_directory=tmp_workspace_dirs["root"],
            agents_directory=tmp_workspace_dirs["agents"],
            documents_directory=tmp_workspace_dirs["documents"],
            artifacts_directory=tmp_workspace_dirs["artifacts"],
            logs_directory=tmp_workspace_dirs["logs"],
        )
        assert ws.documents_directory == tmp_workspace_dirs["documents"]
        assert ws.artifacts_directory == tmp_workspace_dirs["artifacts"]
        assert ws.logs_directory == tmp_workspace_dirs["logs"]


# ── Get ───────────────────────────────────────────────


class TestWorkspaceGet:
    @pytest.mark.asyncio
    async def test_get_by_id(self, db_session: AsyncSession, tmp_workspace_dirs: dict) -> None:
        svc = WorkspaceService(db_session)
        created = await svc.create(
            name="Find Me",
            root_directory=tmp_workspace_dirs["root"],
            agents_directory=tmp_workspace_dirs["agents"],
        )
        found = await svc.get(created.id)
        assert found is not None
        assert found.name == "Find Me"

    @pytest.mark.asyncio
    async def test_get_not_found(self, db_session: AsyncSession) -> None:
        svc = WorkspaceService(db_session)
        found = await svc.get("nonexistent-id")
        assert found is None

    @pytest.mark.asyncio
    async def test_get_by_slug(self, db_session: AsyncSession, tmp_workspace_dirs: dict) -> None:
        svc = WorkspaceService(db_session)
        await svc.create(
            name="By Slug",
            root_directory=tmp_workspace_dirs["root"],
            agents_directory=tmp_workspace_dirs["agents"],
        )
        found = await svc.get_by_slug("by-slug")
        assert found is not None
        assert found.name == "By Slug"


# ── List ──────────────────────────────────────────────


class TestWorkspaceList:
    @pytest.mark.asyncio
    async def test_list_empty(self, db_session: AsyncSession) -> None:
        svc = WorkspaceService(db_session)
        result = await svc.list_all()
        assert result == []

    @pytest.mark.asyncio
    async def test_list_all(self, db_session: AsyncSession, tmp_workspace_dirs: dict) -> None:
        svc = WorkspaceService(db_session)
        await svc.create(name="WS-1", root_directory=tmp_workspace_dirs["root"], agents_directory=tmp_workspace_dirs["agents"])
        await svc.create(name="WS-2", root_directory=tmp_workspace_dirs["root"], agents_directory=tmp_workspace_dirs["agents"])
        result = await svc.list_all()
        assert len(result) == 2

    @pytest.mark.asyncio
    async def test_list_excludes_archived(self, db_session: AsyncSession, tmp_workspace_dirs: dict) -> None:
        svc = WorkspaceService(db_session)
        ws = await svc.create(name="Active", root_directory=tmp_workspace_dirs["root"], agents_directory=tmp_workspace_dirs["agents"])
        ws2 = await svc.create(name="Archived", root_directory=tmp_workspace_dirs["root"], agents_directory=tmp_workspace_dirs["agents"])
        await svc.update(ws2.id, status="archived")

        active_only = await svc.list_all()
        assert len(active_only) == 1
        assert active_only[0].name == "Active"

        all_ws = await svc.list_all(include_archived=True)
        assert len(all_ws) == 2


# ── Update ────────────────────────────────────────────


class TestWorkspaceUpdate:
    @pytest.mark.asyncio
    async def test_update_name(self, db_session: AsyncSession, tmp_workspace_dirs: dict) -> None:
        svc = WorkspaceService(db_session)
        ws = await svc.create(name="Original", root_directory=tmp_workspace_dirs["root"], agents_directory=tmp_workspace_dirs["agents"])
        updated = await svc.update(ws.id, name="Renamed")
        assert updated is not None
        assert updated.name == "Renamed"
        assert updated.slug == "renamed"

    @pytest.mark.asyncio
    async def test_update_description(self, db_session: AsyncSession, tmp_workspace_dirs: dict) -> None:
        svc = WorkspaceService(db_session)
        ws = await svc.create(name="Desc WS", root_directory=tmp_workspace_dirs["root"], agents_directory=tmp_workspace_dirs["agents"])
        updated = await svc.update(ws.id, description="New description")
        assert updated is not None
        assert updated.description == "New description"

    @pytest.mark.asyncio
    async def test_update_not_found(self, db_session: AsyncSession) -> None:
        svc = WorkspaceService(db_session)
        result = await svc.update("nonexistent", name="nope")
        assert result is None


# ── Set Default ───────────────────────────────────────


class TestWorkspaceSetDefault:
    @pytest.mark.asyncio
    async def test_set_default(self, db_session: AsyncSession, tmp_workspace_dirs: dict) -> None:
        svc = WorkspaceService(db_session)
        ws1 = await svc.create(name="WS-1", root_directory=tmp_workspace_dirs["root"], agents_directory=tmp_workspace_dirs["agents"], is_default=True)
        ws2 = await svc.create(name="WS-2", root_directory=tmp_workspace_dirs["root"], agents_directory=tmp_workspace_dirs["agents"])

        assert ws1.is_default is True
        assert ws2.is_default is False

        result = await svc.set_default(ws2.id)
        assert result is not None
        assert result.is_default is True

        # Refresh ws1 to see update
        refreshed_ws1 = await svc.get(ws1.id)
        assert refreshed_ws1 is not None
        assert refreshed_ws1.is_default is False

    @pytest.mark.asyncio
    async def test_set_default_not_found(self, db_session: AsyncSession) -> None:
        svc = WorkspaceService(db_session)
        result = await svc.set_default("nonexistent")
        assert result is None

    @pytest.mark.asyncio
    async def test_get_default(self, db_session: AsyncSession, tmp_workspace_dirs: dict) -> None:
        svc = WorkspaceService(db_session)
        await svc.create(name="Default WS", root_directory=tmp_workspace_dirs["root"], agents_directory=tmp_workspace_dirs["agents"], is_default=True)

        default = await svc.get_default()
        assert default is not None
        assert default.name == "Default WS"


# ── Validate Paths ────────────────────────────────────


class TestWorkspaceValidation:
    @pytest.mark.asyncio
    async def test_valid_paths(self, db_session: AsyncSession, tmp_workspace_dirs: dict) -> None:
        svc = WorkspaceService(db_session)
        ws = await svc.create(
            name="Valid",
            root_directory=tmp_workspace_dirs["root"],
            agents_directory=tmp_workspace_dirs["agents"],
            documents_directory=tmp_workspace_dirs["documents"],
        )
        errors = svc.validate_paths(ws)
        assert errors == []

    @pytest.mark.asyncio
    async def test_nonexistent_root(self, db_session: AsyncSession) -> None:
        svc = WorkspaceService(db_session)
        ws = await svc.create(
            name="Bad Root",
            root_directory="/nonexistent/root/path",
            agents_directory="/nonexistent/root/path/agents",
        )
        errors = svc.validate_paths(ws)
        assert len(errors) == 1
        assert "Root directory does not exist" in errors[0]

    @pytest.mark.asyncio
    async def test_agents_outside_root(self, db_session: AsyncSession, tmp_workspace_dirs: dict) -> None:
        svc = WorkspaceService(db_session)
        # Create a separate temp dir outside root
        with tempfile.TemporaryDirectory() as outside_dir:
            ws = await svc.create(
                name="Outside",
                root_directory=tmp_workspace_dirs["root"],
                agents_directory=outside_dir,
            )
            errors = svc.validate_paths(ws)
            assert len(errors) == 1
            assert "must be within root" in errors[0]

    @pytest.mark.asyncio
    async def test_nonexistent_agents_dir(self, db_session: AsyncSession, tmp_workspace_dirs: dict) -> None:
        svc = WorkspaceService(db_session)
        ws = await svc.create(
            name="No Agents",
            root_directory=tmp_workspace_dirs["root"],
            agents_directory=os.path.join(tmp_workspace_dirs["root"], "nonexistent"),
        )
        errors = svc.validate_paths(ws)
        assert len(errors) == 1
        assert "Agents directory does not exist" in errors[0]


# ── Scan Agents ───────────────────────────────────────


class TestWorkspaceScan:
    @pytest.mark.asyncio
    async def test_scan_empty(self, db_session: AsyncSession, tmp_workspace_dirs: dict) -> None:
        svc = WorkspaceService(db_session)
        ws = await svc.create(
            name="Empty",
            root_directory=tmp_workspace_dirs["root"],
            agents_directory=tmp_workspace_dirs["agents"],
        )
        count = await svc.scan_agents(ws.id)
        assert count == 0

    @pytest.mark.asyncio
    async def test_scan_with_agents(self, db_session: AsyncSession, tmp_workspace_dirs: dict) -> None:
        svc = WorkspaceService(db_session)
        # Create some agent directories with agent.yaml
        for name in ["agent_a", "agent_b"]:
            agent_dir = os.path.join(tmp_workspace_dirs["agents"], name)
            os.makedirs(agent_dir)
            with open(os.path.join(agent_dir, "agent.yaml"), "w") as f:
                f.write(f"name: {name}\n")

        ws = await svc.create(
            name="With Agents",
            root_directory=tmp_workspace_dirs["root"],
            agents_directory=tmp_workspace_dirs["agents"],
        )
        count = await svc.scan_agents(ws.id)
        assert count == 2

    @pytest.mark.asyncio
    async def test_scan_not_found(self, db_session: AsyncSession) -> None:
        svc = WorkspaceService(db_session)
        count = await svc.scan_agents("nonexistent")
        assert count == 0
