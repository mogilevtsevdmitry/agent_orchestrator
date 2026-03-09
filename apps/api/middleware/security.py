"""Authentication, RBAC, and tenant context middleware."""

from __future__ import annotations

from typing import cast

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from libs.domain.config import Settings, get_settings
from libs.domain.tenancy import Role, TenantContext, clear_tenant, set_tenant

_PUBLIC_PATHS = {"/docs", "/redoc", "/openapi.json"}
_WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


class APISecurityMiddleware(BaseHTTPMiddleware):
    """Enforce API key auth, role checks, and tenant context propagation."""

    async def dispatch(self, request: Request, call_next):
        settings = _settings_from_request(request)
        path = request.url.path

        if (
            not settings.auth_enabled
            or path in _PUBLIC_PATHS
            or path.startswith("/docs")
            or path.startswith("/health")
        ):
            return await call_next(request)

        api_key = request.headers.get("x-api-key", "").strip()
        if not api_key:
            return JSONResponse({"detail": "Missing API key"}, status_code=401)

        if not settings.api_keys_set and not settings.admin_api_keys_set:
            return JSONResponse({"detail": "Auth is enabled but no API keys are configured"}, status_code=503)

        is_admin_key = api_key in settings.admin_api_keys_set
        is_user_key = api_key in settings.api_keys_set
        if not is_user_key and not is_admin_key:
            return JSONResponse({"detail": "Invalid API key"}, status_code=401)

        tenant_id = request.headers.get("x-tenant-id", settings.default_tenant_id).strip() or settings.default_tenant_id
        user_id = request.headers.get("x-user-id", "api-user").strip() or "api-user"
        roles = _parse_roles(request.headers.get("x-user-roles", ""))
        if is_admin_key and Role.ADMIN not in roles:
            roles.append(Role.ADMIN)
        if not roles:
            roles = [Role.VIEWER]

        context = TenantContext(
            tenant_id=tenant_id,
            user_id=user_id,
            roles=roles,
        )
        request.state.tenant_context = context
        set_tenant(tenant_id)

        try:
            if request.method in _WRITE_METHODS and not context.can_write():
                return JSONResponse({"detail": "Write access is forbidden for current role"}, status_code=403)

            if _is_approval_decision_path(path) and not context.can_approve():
                return JSONResponse({"detail": "Approval action requires reviewer/admin role"}, status_code=403)

            return await call_next(request)
        finally:
            clear_tenant()


def _settings_from_request(request: Request) -> Settings:
    settings = getattr(request.app.state, "settings", None)
    if settings is None:
        return get_settings()
    return cast(Settings, settings)


def _parse_roles(value: str) -> list[Role]:
    if not value.strip():
        return []

    roles: list[Role] = []
    for raw in value.split(","):
        candidate = raw.strip().lower()
        if not candidate:
            continue
        try:
            role = Role(candidate)
        except ValueError:
            continue
        if role not in roles:
            roles.append(role)
    return roles


def _is_approval_decision_path(path: str) -> bool:
    if not path.startswith("/api/v1/approvals/"):
        return False
    return path.endswith("/approve") or path.endswith("/reject")
