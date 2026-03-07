"""Load agent definitions from filesystem."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import yaml

from libs.domain.schemas import AgentSchema, ModelProfile


def _compute_version_hash(agent_dir: Path) -> str:
    """Compute hash of agent files to detect changes."""
    hasher = hashlib.sha256()
    for f in sorted(agent_dir.rglob("*")):
        if f.is_file():
            hasher.update(f.read_bytes())
    return hasher.hexdigest()[:12]


def load_agent_yaml(agent_dir: Path) -> dict[str, Any]:
    """Load and parse agent.yaml from a directory."""
    yaml_path = agent_dir / "agent.yaml"
    if not yaml_path.exists():
        msg = f"agent.yaml not found in {agent_dir}"
        raise FileNotFoundError(msg)
    with open(yaml_path) as f:
        return yaml.safe_load(f)


def load_system_prompt(agent_dir: Path) -> str:
    """Load system_prompt.md if it exists."""
    prompt_path = agent_dir / "system_prompt.md"
    if prompt_path.exists():
        return prompt_path.read_text()
    return ""


def load_agent_from_dir(agent_dir: Path) -> AgentSchema:
    """Load a complete agent definition from a directory."""
    data = load_agent_yaml(agent_dir)
    version = _compute_version_hash(agent_dir)

    model_profile_data = data.get("model_profile", {})
    model_profile = ModelProfile(**model_profile_data)

    return AgentSchema(
        name=data["name"],
        description=data.get("description", ""),
        version=version,
        capabilities=data.get("capabilities", []),
        model_profile=model_profile,
        tool_grants=data.get("tool_grants", []),
        policies=data.get("policies", {}),
        root_path=str(agent_dir),
    )


def scan_agents_dir(agents_dir: Path) -> list[AgentSchema]:
    """Scan agents directory and load all agent definitions."""
    agents: list[AgentSchema] = []
    if not agents_dir.exists():
        return agents

    for child in sorted(agents_dir.iterdir()):
        if child.is_dir() and (child / "agent.yaml").exists():
            agent = load_agent_from_dir(child)
            agents.append(agent)
    return agents
