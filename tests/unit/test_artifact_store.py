"""Tests for artifact store."""

from pathlib import Path

from libs.runtime.artifact_store import FileArtifactStore


class TestFileArtifactStore:
    def setup_method(self) -> None:
        import tempfile

        self.tmp = Path(tempfile.mkdtemp())
        self.store = FileArtifactStore(self.tmp)

    def test_save_and_get(self) -> None:
        meta = self.store.save("run-1", "step-1", "hello world", "output.txt")

        assert meta["size_bytes"] == 11
        assert meta["checksum"]
        assert meta["mime_type"] == "text/plain"

        content = self.store.get("run-1", "step-1", "output.txt")
        assert content == b"hello world"

    def test_save_bytes(self) -> None:
        data = b"\x89PNG\r\n"
        meta = self.store.save("run-1", "step-1", data, "image.png", "image/png")
        assert meta["size_bytes"] == len(data)
        assert meta["mime_type"] == "image/png"

    def test_get_nonexistent(self) -> None:
        result = self.store.get("run-1", "step-1", "missing.txt")
        assert result is None

    def test_list_artifacts(self) -> None:
        self.store.save("run-1", "s1", "file1", "a.txt")
        self.store.save("run-1", "s1", "file2", "b.txt")
        self.store.save("run-1", "s2", "file3", "c.txt")

        # List all for run
        all_artifacts = self.store.list_artifacts("run-1")
        assert len(all_artifacts) == 3

        # List for specific step
        step_artifacts = self.store.list_artifacts("run-1", "s1")
        assert len(step_artifacts) == 2

    def test_list_empty(self) -> None:
        result = self.store.list_artifacts("nonexistent")
        assert result == []

    def test_checksum_deterministic(self) -> None:
        m1 = self.store.save("r1", "s1", "same content", "a.txt")
        m2 = self.store.save("r2", "s2", "same content", "b.txt")
        assert m1["checksum"] == m2["checksum"]
