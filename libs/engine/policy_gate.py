"""Runtime permission checks and action-level approvals."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse

from sqlalchemy import select

from libs.domain.db.models import ApprovalModel, PermissionProfileModel, WorkspaceModel
from libs.domain.enums import ApprovalStatus
from libs.engine.approval import ApprovalService
from libs.permissions.enforcement import PermissionEnforcer

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from libs.domain.db.models import RunModel, StepModel
    from libs.domain.schemas import AgentSchema


class ActionApprovalRequired(Exception):
    """Raised when action execution must pause until approval is granted."""

    def __init__(self, *, approval_id: str, action_type: str, reason: str) -> None:
        super().__init__(reason)
        self.approval_id = approval_id
        self.action_type = action_type


class RuntimeActionPolicyGate:
    """Evaluates permission profiles for runtime actions."""

    def __init__(
        self,
        *,
        session: AsyncSession,
        resolve_workspace_path: Callable[..., Awaitable[Path]],
        redact_action_payload: Callable[[dict[str, Any]], dict[str, Any]],
        action_signature: Callable[[str, dict[str, Any]], str],
    ) -> None:
        self.session = session
        self._resolve_workspace_path = resolve_workspace_path
        self._redact_action_payload = redact_action_payload
        self._action_signature = action_signature

    async def enforce(
        self,
        *,
        run: RunModel,
        step_model: StepModel,
        agent: AgentSchema,
        action: dict[str, Any],
        action_type: str,
    ) -> None:
        enforcer = await self.get_permission_enforcer(run=run, agent=agent)
        if enforcer is None:
            return

        policy_result = None
        approval_type = "runtime_action"
        approval_subject = action_type

        if action_type == "system.file.read":
            raw_path = str(action.get("path", "")).strip()
            if raw_path:
                resolved = await self._resolve_workspace_path(run=run, raw_path=raw_path)
                policy_result = enforcer.check_file_read(str(resolved))
                approval_subject = str(resolved)
                approval_type = "file_read"
        elif action_type == "system.file.write":
            raw_path = str(action.get("path", "")).strip()
            if raw_path:
                resolved = await self._resolve_workspace_path(run=run, raw_path=raw_path)
                policy_result = enforcer.check_file_write(str(resolved))
                approval_subject = str(resolved)
                approval_type = "file_write"
        elif action_type == "system.shell.run":
            policy_result = enforcer.check_shell()
            approval_type = "shell_access"
            approval_subject = str(action.get("command", "")).strip() or action_type
        elif action_type == "system.network.fetch":
            domain = self.extract_action_domain(action=action)
            if domain:
                policy_result = enforcer.check_network(domain)
                approval_type = "network_access"
                approval_subject = domain
        elif action_type.startswith("github."):
            policy_result = enforcer.check_network("api.github.com")
            approval_type = "github_action"
            approval_subject = str(action.get("repository", "")).strip() or action_type

        if policy_result is None:
            return
        if not policy_result.allowed:
            reason = policy_result.reason or f"Action '{action_type}' is denied by permission profile"
            raise RuntimeError(reason)
        if not policy_result.requires_approval:
            return

        approval_payload = {
            "approval_key": self.build_action_approval_key(action_type=action_type, action=action),
            "action_type": action_type,
            "action": self._redact_action_payload(action),
            "subject": approval_subject,
            "agent_id": agent.id,
            "agent_name": agent.name,
            "permission_profile_id": str((run.config or {}).get("permission_profile_id", "")).strip()
            if isinstance(getattr(run, "config", None), dict)
            else "",
            "queue_policy": dict((run.config or {}).get("queue_policy", {}))
            if isinstance((run.config or {}).get("queue_policy"), dict)
            else {},
        }
        await self.ensure_action_approval(
            run=run,
            step_model=step_model,
            agent=agent,
            approval_type=approval_type,
            approval_payload=approval_payload,
        )

    async def get_permission_enforcer(
        self,
        *,
        run: RunModel,
        agent: AgentSchema,
    ) -> PermissionEnforcer | None:
        workspace_id = str(getattr(run, "workspace_id", "") or "").strip()
        if not workspace_id:
            return None

        workspace_result = await self.session.execute(
            select(WorkspaceModel).where(WorkspaceModel.id == workspace_id)
        )
        workspace = workspace_result.scalar_one_or_none()
        if workspace is None:
            return None

        config = run.config if isinstance(getattr(run, "config", None), dict) else {}
        profile_id = str(config.get("permission_profile_id", "") or "").strip()
        if not profile_id:
            profile_id = str(getattr(agent, "permission_profile_id", "") or "").strip()
        if not profile_id:
            profile_id = str(getattr(workspace, "default_permission_profile_id", "") or "").strip()
        if not profile_id:
            return None

        profile_result = await self.session.execute(
            select(PermissionProfileModel).where(PermissionProfileModel.id == profile_id)
        )
        profile = profile_result.scalar_one_or_none()
        if profile is None or not bool(getattr(profile, "enabled", True)):
            return None

        return PermissionEnforcer(profile, workspace)

    async def ensure_action_approval(
        self,
        *,
        run: RunModel,
        step_model: StepModel,
        agent: AgentSchema,
        approval_type: str,
        approval_payload: dict[str, Any],
    ) -> None:
        approval_key = str(approval_payload.get("approval_key", "")).strip()
        existing = await self.get_latest_matching_action_approval(
            step_id=step_model.id,
            approval_type=approval_type,
            approval_key=approval_key,
        )
        if existing is not None:
            status = ApprovalStatus(existing.status)
            if status == ApprovalStatus.APPROVED:
                return
            if status == ApprovalStatus.PENDING:
                raise ActionApprovalRequired(
                    approval_id=existing.id,
                    action_type=str(approval_payload.get("action_type", "")),
                    reason=f"Action '{approval_payload.get('action_type', approval_type)}' is waiting for approval",
                )
            if status == ApprovalStatus.REJECTED:
                raise RuntimeError(
                    f"Action '{approval_payload.get('action_type', approval_type)}' approval was rejected"
                )

        approval_service = ApprovalService(self.session)
        approval = await approval_service.create_approval(
            step_id=step_model.id,
            run_id=run.id,
            agent_id=agent.id,
            approval_type=approval_type,
            request_payload=approval_payload,
        )
        raise ActionApprovalRequired(
            approval_id=approval.id,
            action_type=str(approval_payload.get("action_type", "")),
            reason=f"Action '{approval_payload.get('action_type', approval_type)}' requires approval",
        )

    async def get_latest_matching_action_approval(
        self,
        *,
        step_id: str,
        approval_type: str,
        approval_key: str,
    ) -> ApprovalModel | None:
        result = await self.session.execute(
            select(ApprovalModel)
            .where(
                ApprovalModel.step_id == step_id,
                ApprovalModel.approval_type == approval_type,
            )
            .order_by(ApprovalModel.created_at.desc())
        )
        for approval in result.scalars().all():
            payload = approval.request_payload if isinstance(approval.request_payload, dict) else {}
            if str(payload.get("approval_key", "")).strip() == approval_key:
                return approval
        return None

    def build_action_approval_key(self, *, action_type: str, action: dict[str, Any]) -> str:
        signature_payload = {"type": action_type}
        for key in ("path", "repository", "url", "command", "workflow_id", "pr_number"):
            value = action.get(key)
            if value not in (None, ""):
                signature_payload[key] = value
        return self._action_signature(action_type, signature_payload)

    @staticmethod
    def extract_action_domain(*, action: dict[str, Any]) -> str:
        raw_url = str(action.get("url", "")).strip()
        if not raw_url:
            return ""
        parsed = urlparse(raw_url)
        return (parsed.hostname or "").strip().lower()
