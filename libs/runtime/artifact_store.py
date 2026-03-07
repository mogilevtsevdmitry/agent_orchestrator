"""Artifact storage for step outputs."""

from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any


class ArtifactStoreInterface(ABC):
    """Abstract artifact storage."""

    @abstractmethod
    def save(
        self,
        run_id: str,
        step_id: str,
        content: str | bytes,
        filename: str,
        mime_type: str = "text/plain",
    ) -> dict[str, Any]:
        ...

    @abstractmethod
    def get(self, run_id: str, step_id: str, filename: str) -> bytes | None:
        ...

    @abstractmethod
    def list_artifacts(self, run_id: str, step_id: str | None = None) -> list[dict[str, Any]]:
        ...


class FileArtifactStore(ArtifactStoreInterface):
    """File-system based artifact storage."""

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir

    def save(
        self,
        run_id: str,
        step_id: str,
        content: str | bytes,
        filename: str,
        mime_type: str = "text/plain",
    ) -> dict[str, Any]:
        target_dir = self.base_dir / run_id / step_id
        target_dir.mkdir(parents=True, exist_ok=True)

        data = content.encode() if isinstance(content, str) else content
        target_path = target_dir / filename
        target_path.write_bytes(data)

        checksum = hashlib.sha256(data).hexdigest()

        return {
            "path": str(target_path),
            "checksum": checksum,
            "mime_type": mime_type,
            "size_bytes": len(data),
        }

    def get(self, run_id: str, step_id: str, filename: str) -> bytes | None:
        path = self.base_dir / run_id / step_id / filename
        if not path.exists():
            return None
        return path.read_bytes()

    def list_artifacts(self, run_id: str, step_id: str | None = None) -> list[dict[str, Any]]:
        if step_id:
            search_dir = self.base_dir / run_id / step_id
        else:
            search_dir = self.base_dir / run_id

        if not search_dir.exists():
            return []

        results = []
        for f in search_dir.rglob("*"):
            if f.is_file():
                data = f.read_bytes()
                results.append(
                    {
                        "path": str(f),
                        "filename": f.name,
                        "checksum": hashlib.sha256(data).hexdigest(),
                        "size_bytes": len(data),
                    }
                )
        return results
