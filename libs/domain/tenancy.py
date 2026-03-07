"""Multi-tenant isolation."""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass
from enum import StrEnum

# Tenant context for the current request
_current_tenant: ContextVar[str | None] = ContextVar("current_tenant", default=None)


class Role(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    OPERATOR = "operator"
    REVIEWER = "reviewer"
    VIEWER = "viewer"


@dataclass
class TenantContext:
    tenant_id: str
    user_id: str
    roles: list[Role]

    def has_role(self, role: Role) -> bool:
        return role in self.roles

    def can_write(self) -> bool:
        return any(r in (Role.OWNER, Role.ADMIN, Role.OPERATOR) for r in self.roles)

    def can_approve(self) -> bool:
        return any(r in (Role.OWNER, Role.ADMIN, Role.REVIEWER) for r in self.roles)


def set_tenant(tenant_id: str) -> None:
    _current_tenant.set(tenant_id)


def get_tenant() -> str | None:
    return _current_tenant.get()


def clear_tenant() -> None:
    _current_tenant.set(None)
