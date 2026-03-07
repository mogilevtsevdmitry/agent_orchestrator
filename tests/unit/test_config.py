from pathlib import Path

from libs.domain.config import Settings


def test_settings_defaults() -> None:
    settings = Settings(
        database_url="postgresql+asyncpg://test:test@localhost/test",
        orchestrator_root_dir="/tmp/test_orch",
    )
    assert settings.default_model == "gpt-4o-mini"
    assert settings.orchestrator_root_dir == Path("/tmp/test_orch").resolve()
    assert settings.agents_dir == Path("/tmp/test_orch").resolve() / "agents"
    assert settings.artifacts_dir == Path("/tmp/test_orch").resolve() / "storage" / "artifacts"


def test_settings_expand_home() -> None:
    settings = Settings(
        database_url="postgresql+asyncpg://test:test@localhost/test",
        orchestrator_root_dir="~/my_orch",
    )
    assert "~" not in str(settings.orchestrator_root_dir)
    assert settings.orchestrator_root_dir.is_absolute()


def test_settings_ensure_dirs(tmp_path: Path) -> None:
    settings = Settings(
        database_url="postgresql+asyncpg://test:test@localhost/test",
        orchestrator_root_dir=str(tmp_path / "orch_test"),
    )
    settings.ensure_dirs()
    assert settings.agents_dir.exists()
    assert settings.artifacts_dir.exists()
    assert settings.logs_dir.exists()
