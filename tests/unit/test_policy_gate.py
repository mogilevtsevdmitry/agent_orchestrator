"""Tests for runtime action policy gate."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from libs.domain.db.models import PermissionProfileModel, RunModel, WorkspaceModel
from libs.engine.policy_gate import RuntimeActionPolicyGate


@pytest.mark.asyncio
async def test_run_config_permission_profile_overrides_agent_and_workspace(db_session):
    workspace = WorkspaceModel(
        id="ws-1",
        name="Workspace",
        slug="workspace",
        root_directory="/tmp/workspace",
        agents_directory="/tmp/workspace/agents",
        artifacts_directory="/tmp/workspace/artifacts",
        default_permission_profile_id="workspace-profile",
    )
    workspace_profile = PermissionProfileModel(
        id="workspace-profile",
        name="Workspace Profile",
        slug="workspace-profile",
        file_read_scope="workspace_only",
        file_write_scope="none",
        allowed_directories_json=[],
        network_access_mode="denied",
        allowed_domains_json=[],
        shell_access=False,
        tool_access_mode="none",
        allowed_tools_json=[],
        enabled=True,
    )
    run_profile = PermissionProfileModel(
        id="run-profile",
        name="Run Profile",
        slug="run-profile",
        file_read_scope="allowed_dirs",
        file_write_scope="allowed_dirs",
        allowed_directories_json=["/tmp/override"],
        network_access_mode="whitelist_only",
        allowed_domains_json=["api.github.com"],
        shell_access=False,
        tool_access_mode="none",
        allowed_tools_json=[],
        enabled=True,
    )
    db_session.add_all([workspace, workspace_profile, run_profile])
    await db_session.commit()

    gate = RuntimeActionPolicyGate(
        session=db_session,
        resolve_workspace_path=lambda **kwargs: None,
        redact_action_payload=lambda action: action,
        action_signature=lambda _action_type, action: str(action),
    )
    run = RunModel(
        id="run-1",
        user_task="Task",
        status="created",
        workspace_id=workspace.id,
        config={"permission_profile_id": run_profile.id},
    )
    agent = SimpleNamespace(id="agent-1", name="agent", permission_profile_id="agent-profile")

    enforcer = await gate.get_permission_enforcer(run=run, agent=agent)

    assert enforcer is not None
    assert enforcer.profile.id == run_profile.id
