"""Workspace management service."""

from __future__ import annotations

import re
import uuid
from pathlib import Path

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from libs.domain.db.models import AgentModel, WorkspaceModel
from libs.domain.enums import WorkspaceStatus


def _slugify(text: str) -> str:
    """Convert text to URL-friendly slug."""
    slug = text.lower().strip()
    slug = re.sub(r"[^\w\s-]", "", slug)
    slug = re.sub(r"[\s_]+", "-", slug)
    slug = re.sub(r"-+", "-", slug)
    return slug.strip("-")


class WorkspaceService:
    """Service for workspace CRUD and management operations."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        name: str,
        root_directory: str,
        agents_directory: str,
        *,
        description: str = "",
        documents_directory: str = "",
        artifacts_directory: str = "",
        logs_directory: str = "",
        is_default: bool = False,
    ) -> WorkspaceModel:
        """Create a new workspace."""
        workspace = WorkspaceModel(
            id=str(uuid.uuid4()),
            name=name,
            slug=_slugify(name),
            description=description,
            status=WorkspaceStatus.ACTIVE,
            root_directory=root_directory,
            agents_directory=agents_directory,
            documents_directory=documents_directory,
            artifacts_directory=artifacts_directory,
            logs_directory=logs_directory,
            is_default=is_default,
        )
        if is_default:
            await self._clear_default()
        self.session.add(workspace)
        await self.session.commit()
        await self.session.refresh(workspace)
        return workspace

    async def get(self, workspace_id: str) -> WorkspaceModel | None:
        """Get workspace by ID."""
        result = await self.session.execute(
            select(WorkspaceModel).where(WorkspaceModel.id == workspace_id)
        )
        return result.scalar_one_or_none()

    async def get_by_slug(self, slug: str) -> WorkspaceModel | None:
        """Get workspace by slug."""
        result = await self.session.execute(
            select(WorkspaceModel).where(WorkspaceModel.slug == slug)
        )
        return result.scalar_one_or_none()

    async def list_all(self, *, include_archived: bool = False) -> list[WorkspaceModel]:
        """List all workspaces."""
        stmt = select(WorkspaceModel).order_by(WorkspaceModel.created_at.desc())
        if not include_archived:
            stmt = stmt.where(WorkspaceModel.status == WorkspaceStatus.ACTIVE)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def update(
        self,
        workspace_id: str,
        **kwargs: str | bool | None,
    ) -> WorkspaceModel | None:
        """Update workspace fields."""
        workspace = await self.get(workspace_id)
        if not workspace:
            return None

        allowed_fields = {
            "name", "description", "status",
            "root_directory", "agents_directory",
            "documents_directory", "artifacts_directory", "logs_directory",
            "default_provider_id", "default_permission_profile_id",
        }
        for key, value in kwargs.items():
            if key in allowed_fields and value is not None:
                setattr(workspace, key, value)
        # Update slug if name changed
        if "name" in kwargs and kwargs["name"] is not None:
            workspace.slug = _slugify(str(kwargs["name"]))

        await self.session.commit()
        await self.session.refresh(workspace)
        return workspace

    async def set_default(self, workspace_id: str) -> WorkspaceModel | None:
        """Set workspace as default, clearing previous default."""
        workspace = await self.get(workspace_id)
        if not workspace:
            return None
        await self._clear_default()
        workspace.is_default = True
        await self.session.commit()
        await self.session.refresh(workspace)
        return workspace

    async def get_default(self) -> WorkspaceModel | None:
        """Get the default workspace."""
        result = await self.session.execute(
            select(WorkspaceModel).where(WorkspaceModel.is_default == True)  # noqa: E712
        )
        return result.scalar_one_or_none()

    def validate_paths(self, workspace: WorkspaceModel) -> list[str]:
        """Validate workspace directory paths. Returns list of error messages."""
        errors: list[str] = []
        root = Path(workspace.root_directory).resolve()

        if not root.exists():
            errors.append(f"Root directory does not exist: {workspace.root_directory}")
            return errors

        if not root.is_dir():
            errors.append(f"Root path is not a directory: {workspace.root_directory}")
            return errors

        # Check agents_directory
        agents_path = Path(workspace.agents_directory).resolve()
        if not agents_path.exists():
            errors.append(f"Agents directory does not exist: {workspace.agents_directory}")
        elif not self._is_within(agents_path, root):
            errors.append(
                f"Agents directory must be within root: {workspace.agents_directory}"
            )

        # Check optional directories
        for label, dir_str in [
            ("Documents", workspace.documents_directory),
            ("Artifacts", workspace.artifacts_directory),
            ("Logs", workspace.logs_directory),
        ]:
            if not dir_str:
                continue
            path = Path(dir_str).resolve()
            if not path.exists():
                errors.append(f"{label} directory does not exist: {dir_str}")
            elif not self._is_within(path, root):
                errors.append(f"{label} directory must be within root: {dir_str}")

        return errors

    async def scan_agents(self, workspace_id: str) -> int:
        """Scan agents directory and return count of agents found.

        This is a lightweight scan that counts agent configs found.
        Full sync is done via AgentRegistryService.
        """
        workspace = await self.get(workspace_id)
        if not workspace:
            return 0

        agents_path = Path(workspace.agents_directory)
        if not agents_path.exists():
            return 0

        count = 0
        for child in agents_path.iterdir():
            if child.is_dir() and (child / "agent.yaml").exists():
                count += 1
            elif child.suffix in (".yaml", ".yml") and child.stem != "__pycache__":
                count += 1
        return count

    async def _clear_default(self) -> None:
        """Clear is_default flag from all workspaces."""
        await self.session.execute(
            update(WorkspaceModel)
            .where(WorkspaceModel.is_default == True)  # noqa: E712
            .values(is_default=False)
        )

    @staticmethod
    def _is_within(path: Path, parent: Path) -> bool:
        """Check if path is within parent directory (prevents path traversal)."""
        try:
            path.resolve().relative_to(parent.resolve())
            return True
        except ValueError:
            return False
