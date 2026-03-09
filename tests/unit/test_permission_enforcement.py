"""Unit tests for PermissionEnforcer."""

from __future__ import annotations

import os
import tempfile

import pytest

from libs.domain.db.models import PermissionProfileModel, WorkspaceModel
from libs.permissions.enforcement import PermissionEnforcer


@pytest.fixture
def tmp_workspace():
    """Create temporary workspace structure."""
    with tempfile.TemporaryDirectory() as root:
        agents_dir = os.path.join(root, "agents")
        artifacts_dir = os.path.join(root, "artifacts")
        os.makedirs(agents_dir)
        os.makedirs(artifacts_dir)

        ws = WorkspaceModel(
            id="ws-1",
            name="Test WS",
            slug="test-ws",
            root_directory=root,
            agents_directory=agents_dir,
            artifacts_directory=artifacts_dir,
        )
        yield ws, root, artifacts_dir


def _make_profile(**kwargs) -> PermissionProfileModel:
    """Helper to create a PermissionProfileModel with defaults."""
    defaults = {
        "id": "profile-1",
        "name": "Test",
        "slug": "test",
        "file_read_scope": "workspace_only",
        "file_write_scope": "none",
        "allowed_directories_json": [],
        "network_access_mode": "denied",
        "allowed_domains_json": [],
        "shell_access": False,
        "tool_access_mode": "none",
        "allowed_tools_json": [],
        "requires_approval_for_write": False,
        "requires_approval_for_network": False,
        "enabled": True,
    }
    defaults.update(kwargs)
    return PermissionProfileModel(**defaults)


# ── File Read ──────────────────────────────────────


class TestFileRead:
    def test_read_none_denied(self, tmp_workspace):
        ws, root, _ = tmp_workspace
        profile = _make_profile(file_read_scope="none")
        enforcer = PermissionEnforcer(profile, ws)
        result = enforcer.check_file_read(os.path.join(root, "test.txt"))
        assert result.allowed is False

    def test_read_workspace_only_allowed(self, tmp_workspace):
        ws, root, _ = tmp_workspace
        profile = _make_profile(file_read_scope="workspace_only")
        enforcer = PermissionEnforcer(profile, ws)
        result = enforcer.check_file_read(os.path.join(root, "agents", "agent.yaml"))
        assert result.allowed is True

    def test_read_workspace_only_denied_outside(self, tmp_workspace):
        ws, _, _ = tmp_workspace
        profile = _make_profile(file_read_scope="workspace_only")
        enforcer = PermissionEnforcer(profile, ws)
        result = enforcer.check_file_read("/etc/passwd")
        assert result.allowed is False

    def test_read_allowed_dirs(self, tmp_workspace):
        ws, root, _ = tmp_workspace
        with tempfile.TemporaryDirectory() as extra_dir:
            profile = _make_profile(
                file_read_scope="allowed_dirs",
                allowed_directories_json=[extra_dir],
            )
            enforcer = PermissionEnforcer(profile, ws)

            # Within workspace — allowed
            result = enforcer.check_file_read(os.path.join(root, "test.txt"))
            assert result.allowed is True

            # Within extra dir — allowed
            result = enforcer.check_file_read(os.path.join(extra_dir, "data.csv"))
            assert result.allowed is True

            # Outside both — denied
            result = enforcer.check_file_read("/etc/shadow")
            assert result.allowed is False


# ── File Write ──────────────────────────────────────


class TestFileWrite:
    def test_write_none_denied(self, tmp_workspace):
        ws, root, _ = tmp_workspace
        profile = _make_profile(file_write_scope="none")
        enforcer = PermissionEnforcer(profile, ws)
        result = enforcer.check_file_write(os.path.join(root, "test.txt"))
        assert result.allowed is False

    def test_write_artifacts_only_allowed(self, tmp_workspace):
        ws, _, artifacts_dir = tmp_workspace
        profile = _make_profile(file_write_scope="artifacts_only")
        enforcer = PermissionEnforcer(profile, ws)
        result = enforcer.check_file_write(os.path.join(artifacts_dir, "output.json"))
        assert result.allowed is True

    def test_write_artifacts_only_denied_outside(self, tmp_workspace):
        ws, root, _ = tmp_workspace
        profile = _make_profile(file_write_scope="artifacts_only")
        enforcer = PermissionEnforcer(profile, ws)
        result = enforcer.check_file_write(os.path.join(root, "agents", "hack.py"))
        assert result.allowed is False

    def test_write_requires_approval(self, tmp_workspace):
        ws, _, artifacts_dir = tmp_workspace
        profile = _make_profile(
            file_write_scope="artifacts_only",
            requires_approval_for_write=True,
        )
        enforcer = PermissionEnforcer(profile, ws)
        result = enforcer.check_file_write(os.path.join(artifacts_dir, "output.json"))
        assert result.allowed is True
        assert result.requires_approval is True

    def test_write_allowed_dirs(self, tmp_workspace):
        ws, root, _ = tmp_workspace
        profile = _make_profile(file_write_scope="allowed_dirs")
        enforcer = PermissionEnforcer(profile, ws)
        result = enforcer.check_file_write(os.path.join(root, "output.txt"))
        assert result.allowed is True


# ── Network ─────────────────────────────────────────


class TestNetwork:
    def test_network_denied(self, tmp_workspace):
        ws, _, _ = tmp_workspace
        profile = _make_profile(network_access_mode="denied")
        enforcer = PermissionEnforcer(profile, ws)
        result = enforcer.check_network("api.openai.com")
        assert result.allowed is False

    def test_network_whitelist_allowed(self, tmp_workspace):
        ws, _, _ = tmp_workspace
        profile = _make_profile(
            network_access_mode="whitelist_only",
            allowed_domains_json=["api.openai.com", "anthropic.com"],
        )
        enforcer = PermissionEnforcer(profile, ws)
        result = enforcer.check_network("api.openai.com")
        assert result.allowed is True

    def test_network_whitelist_subdomain(self, tmp_workspace):
        ws, _, _ = tmp_workspace
        profile = _make_profile(
            network_access_mode="whitelist_only",
            allowed_domains_json=["openai.com"],
        )
        enforcer = PermissionEnforcer(profile, ws)
        result = enforcer.check_network("api.openai.com")
        assert result.allowed is True

    def test_network_whitelist_denied(self, tmp_workspace):
        ws, _, _ = tmp_workspace
        profile = _make_profile(
            network_access_mode="whitelist_only",
            allowed_domains_json=["openai.com"],
        )
        enforcer = PermissionEnforcer(profile, ws)
        result = enforcer.check_network("evil.com")
        assert result.allowed is False

    def test_network_requires_approval(self, tmp_workspace):
        ws, _, _ = tmp_workspace
        profile = _make_profile(
            network_access_mode="whitelist_only",
            allowed_domains_json=["openai.com"],
            requires_approval_for_network=True,
        )
        enforcer = PermissionEnforcer(profile, ws)
        result = enforcer.check_network("api.openai.com")
        assert result.allowed is True
        assert result.requires_approval is True


# ── Shell ───────────────────────────────────────────


class TestShell:
    def test_shell_denied(self, tmp_workspace):
        ws, _, _ = tmp_workspace
        profile = _make_profile(shell_access=False)
        enforcer = PermissionEnforcer(profile, ws)
        result = enforcer.check_shell()
        assert result.allowed is False

    def test_shell_allowed(self, tmp_workspace):
        ws, _, _ = tmp_workspace
        profile = _make_profile(shell_access=True)
        enforcer = PermissionEnforcer(profile, ws)
        result = enforcer.check_shell()
        assert result.allowed is True


# ── Tool ────────────────────────────────────────────


class TestTool:
    def test_tool_none_denied(self, tmp_workspace):
        ws, _, _ = tmp_workspace
        profile = _make_profile(tool_access_mode="none")
        enforcer = PermissionEnforcer(profile, ws)
        result = enforcer.check_tool("python")
        assert result.allowed is False

    def test_tool_whitelist_allowed(self, tmp_workspace):
        ws, _, _ = tmp_workspace
        profile = _make_profile(
            tool_access_mode="whitelist_only",
            allowed_tools_json=["python", "curl"],
        )
        enforcer = PermissionEnforcer(profile, ws)
        result = enforcer.check_tool("python")
        assert result.allowed is True

    def test_tool_whitelist_denied(self, tmp_workspace):
        ws, _, _ = tmp_workspace
        profile = _make_profile(
            tool_access_mode="whitelist_only",
            allowed_tools_json=["python"],
        )
        enforcer = PermissionEnforcer(profile, ws)
        result = enforcer.check_tool("bash")
        assert result.allowed is False
