"""Tests for Agent Registry loader."""

from pathlib import Path

import pytest

from libs.registry.loader import load_agent_from_dir, scan_agents_dir

EXAMPLES_DIR = Path(__file__).parent.parent.parent / "docs" / "examples"


def test_load_agent_from_dir() -> None:
    agent = load_agent_from_dir(EXAMPLES_DIR / "developer")
    assert agent.name == "developer"
    assert "coding" in agent.capabilities
    assert "testing" in agent.capabilities
    assert agent.model_profile.model_name == "gpt-4o-mini"
    assert agent.model_profile.temperature == 0.3
    assert agent.version  # non-empty hash
    assert agent.root_path.endswith("developer")


def test_load_agent_with_policies() -> None:
    agent = load_agent_from_dir(EXAMPLES_DIR / "developer")
    assert agent.policies["max_tokens_per_step"] == 8000
    assert "file_write" in agent.tool_grants


def test_scan_agents_dir() -> None:
    agents = scan_agents_dir(EXAMPLES_DIR)
    assert len(agents) == 2
    names = {a.name for a in agents}
    assert names == {"developer", "reviewer"}


def test_scan_empty_dir(tmp_path: Path) -> None:
    agents = scan_agents_dir(tmp_path)
    assert agents == []


def test_scan_nonexistent_dir() -> None:
    agents = scan_agents_dir(Path("/nonexistent"))
    assert agents == []


def test_load_missing_agent_yaml(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_agent_from_dir(tmp_path)


def test_version_changes_on_file_change(tmp_path: Path) -> None:
    agent_dir = tmp_path / "test_agent"
    agent_dir.mkdir()
    (agent_dir / "agent.yaml").write_text("name: test\ncapabilities: [coding]\n")

    agent1 = load_agent_from_dir(agent_dir)

    (agent_dir / "agent.yaml").write_text("name: test\ncapabilities: [coding, testing]\n")
    agent2 = load_agent_from_dir(agent_dir)

    assert agent1.version != agent2.version
