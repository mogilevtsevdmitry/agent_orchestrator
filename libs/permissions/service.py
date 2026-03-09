"""Permission profile management service."""

from __future__ import annotations

import re
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from libs.domain.db.models import PermissionProfileModel


def _slugify(text: str) -> str:
    """Convert text to URL-friendly slug."""
    slug = text.lower().strip()
    slug = re.sub(r"[^\w\s-]", "", slug)
    slug = re.sub(r"[\s_]+", "-", slug)
    slug = re.sub(r"-+", "-", slug)
    return slug.strip("-")


class PermissionProfileService:
    """Service for permission profile CRUD."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        name: str,
        *,
        description: str = "",
        file_read_scope: str = "workspace_only",
        file_write_scope: str = "none",
        allowed_directories_json: list[str] | None = None,
        network_access_mode: str = "denied",
        allowed_domains_json: list[str] | None = None,
        shell_access: bool = False,
        tool_access_mode: str = "none",
        allowed_tools_json: list[str] | None = None,
        requires_approval_for_write: bool = False,
        requires_approval_for_network: bool = False,
        enabled: bool = True,
    ) -> PermissionProfileModel:
        """Create a new permission profile."""
        profile = PermissionProfileModel(
            id=str(uuid.uuid4()),
            name=name,
            slug=_slugify(name),
            description=description,
            file_read_scope=file_read_scope,
            file_write_scope=file_write_scope,
            allowed_directories_json=allowed_directories_json or [],
            network_access_mode=network_access_mode,
            allowed_domains_json=allowed_domains_json or [],
            shell_access=shell_access,
            tool_access_mode=tool_access_mode,
            allowed_tools_json=allowed_tools_json or [],
            requires_approval_for_write=requires_approval_for_write,
            requires_approval_for_network=requires_approval_for_network,
            enabled=enabled,
        )
        self.session.add(profile)
        await self.session.commit()
        await self.session.refresh(profile)
        return profile

    async def get(self, profile_id: str) -> PermissionProfileModel | None:
        """Get profile by ID."""
        result = await self.session.execute(
            select(PermissionProfileModel).where(PermissionProfileModel.id == profile_id)
        )
        return result.scalar_one_or_none()

    async def get_by_slug(self, slug: str) -> PermissionProfileModel | None:
        """Get profile by slug."""
        result = await self.session.execute(
            select(PermissionProfileModel).where(PermissionProfileModel.slug == slug)
        )
        return result.scalar_one_or_none()

    async def list_all(self, *, enabled_only: bool = False) -> list[PermissionProfileModel]:
        """List all permission profiles."""
        stmt = select(PermissionProfileModel).order_by(PermissionProfileModel.created_at.desc())
        if enabled_only:
            stmt = stmt.where(PermissionProfileModel.enabled == True)  # noqa: E712
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def update(
        self,
        profile_id: str,
        **kwargs: str | bool | list | None,
    ) -> PermissionProfileModel | None:
        """Update profile fields."""
        profile = await self.get(profile_id)
        if not profile:
            return None

        allowed_fields = {
            "name", "description",
            "file_read_scope", "file_write_scope", "allowed_directories_json",
            "network_access_mode", "allowed_domains_json",
            "shell_access",
            "tool_access_mode", "allowed_tools_json",
            "requires_approval_for_write", "requires_approval_for_network",
        }
        for key, value in kwargs.items():
            if key in allowed_fields and value is not None:
                setattr(profile, key, value)
        if "name" in kwargs and kwargs["name"] is not None:
            profile.slug = _slugify(str(kwargs["name"]))

        await self.session.commit()
        await self.session.refresh(profile)
        return profile

    async def enable(self, profile_id: str) -> PermissionProfileModel | None:
        """Enable a profile."""
        profile = await self.get(profile_id)
        if not profile:
            return None
        profile.enabled = True
        await self.session.commit()
        await self.session.refresh(profile)
        return profile

    async def disable(self, profile_id: str) -> PermissionProfileModel | None:
        """Disable a profile."""
        profile = await self.get(profile_id)
        if not profile:
            return None
        profile.enabled = False
        await self.session.commit()
        await self.session.refresh(profile)
        return profile
