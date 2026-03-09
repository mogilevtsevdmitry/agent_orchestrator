"""Permission enforcement engine.

Checks whether a given operation is allowed under a permission profile
within the context of a workspace.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from libs.domain.db.models import PermissionProfileModel, WorkspaceModel


@dataclass
class PolicyResult:
    """Result of a permission check."""

    allowed: bool
    reason: str = ""
    requires_approval: bool = False


class PermissionEnforcer:
    """Enforces permission profile rules in the context of a workspace."""

    def __init__(
        self,
        profile: PermissionProfileModel,
        workspace: WorkspaceModel,
    ) -> None:
        self.profile = profile
        self.workspace = workspace

    # ── File Read ────────────────────────────────────

    def check_file_read(self, path: str) -> PolicyResult:
        """Check if file read is allowed."""
        scope = self.profile.file_read_scope

        if scope == "none":
            return PolicyResult(allowed=False, reason="File read access is denied")

        resolved = Path(path).resolve()

        if scope == "workspace_only":
            root = Path(self.workspace.root_directory).resolve()
            if not self._is_within(resolved, root):
                return PolicyResult(
                    allowed=False,
                    reason=f"File read restricted to workspace root: {self.workspace.root_directory}",
                )
            return PolicyResult(allowed=True)

        if scope == "allowed_dirs":
            dirs = self.profile.allowed_directories_json or []
            workspace_root = Path(self.workspace.root_directory).resolve()
            # Always allow within workspace root
            if self._is_within(resolved, workspace_root):
                return PolicyResult(allowed=True)
            # Check additional allowed directories
            for d in dirs:
                if self._is_within(resolved, Path(d).resolve()):
                    return PolicyResult(allowed=True)
            return PolicyResult(
                allowed=False,
                reason="File read restricted to allowed directories",
            )

        return PolicyResult(allowed=False, reason=f"Unknown file_read_scope: {scope}")

    # ── File Write ───────────────────────────────────

    def check_file_write(self, path: str) -> PolicyResult:
        """Check if file write is allowed."""
        scope = self.profile.file_write_scope

        if scope == "none":
            return PolicyResult(allowed=False, reason="File write access is denied")

        resolved = Path(path).resolve()

        if scope == "artifacts_only":
            artifacts_dir = self.workspace.artifacts_directory
            if not artifacts_dir:
                return PolicyResult(
                    allowed=False,
                    reason="No artifacts directory configured in workspace",
                )
            artifacts_path = Path(artifacts_dir).resolve()
            if not self._is_within(resolved, artifacts_path):
                return PolicyResult(
                    allowed=False,
                    reason=f"File write restricted to artifacts: {artifacts_dir}",
                )
            return PolicyResult(
                allowed=True,
                requires_approval=self.profile.requires_approval_for_write,
            )

        if scope == "allowed_dirs":
            dirs = self.profile.allowed_directories_json or []
            workspace_root = Path(self.workspace.root_directory).resolve()
            if self._is_within(resolved, workspace_root):
                return PolicyResult(
                    allowed=True,
                    requires_approval=self.profile.requires_approval_for_write,
                )
            for d in dirs:
                if self._is_within(resolved, Path(d).resolve()):
                    return PolicyResult(
                        allowed=True,
                        requires_approval=self.profile.requires_approval_for_write,
                    )
            return PolicyResult(
                allowed=False,
                reason="File write restricted to allowed directories",
            )

        return PolicyResult(allowed=False, reason=f"Unknown file_write_scope: {scope}")

    # ── Network ──────────────────────────────────────

    def check_network(self, domain: str) -> PolicyResult:
        """Check if network access to a domain is allowed."""
        mode = self.profile.network_access_mode

        if mode == "denied":
            return PolicyResult(allowed=False, reason="Network access is denied")

        if mode == "whitelist_only":
            allowed = self.profile.allowed_domains_json or []
            domain_lower = domain.lower().strip()
            for allowed_domain in allowed:
                ad = allowed_domain.lower().strip()
                if domain_lower == ad or domain_lower.endswith("." + ad):
                    return PolicyResult(
                        allowed=True,
                        requires_approval=self.profile.requires_approval_for_network,
                    )
            return PolicyResult(
                allowed=False,
                reason=f"Domain '{domain}' not in allowed list",
            )

        return PolicyResult(allowed=False, reason=f"Unknown network_access_mode: {mode}")

    # ── Shell ────────────────────────────────────────

    def check_shell(self) -> PolicyResult:
        """Check if shell access is allowed."""
        if not self.profile.shell_access:
            return PolicyResult(allowed=False, reason="Shell access is denied")
        return PolicyResult(allowed=True)

    # ── Tool ─────────────────────────────────────────

    def check_tool(self, tool_name: str) -> PolicyResult:
        """Check if a specific tool is allowed."""
        mode = self.profile.tool_access_mode

        if mode == "none":
            return PolicyResult(allowed=False, reason="Tool access is denied")

        if mode == "whitelist_only":
            allowed = self.profile.allowed_tools_json or []
            if tool_name in allowed:
                return PolicyResult(allowed=True)
            return PolicyResult(
                allowed=False,
                reason=f"Tool '{tool_name}' not in allowed list",
            )

        return PolicyResult(allowed=False, reason=f"Unknown tool_access_mode: {mode}")

    # ── Private ──────────────────────────────────────

    @staticmethod
    def _is_within(path: Path, parent: Path) -> bool:
        """Check if path is within parent directory."""
        try:
            path.resolve().relative_to(parent.resolve())
            return True
        except ValueError:
            return False
