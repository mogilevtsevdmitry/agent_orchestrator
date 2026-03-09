"""Filesystem browsing API router."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

router = APIRouter(prefix="/api/v1/fs", tags=["filesystem"])


class FsEntry(BaseModel):
    name: str
    path: str
    is_dir: bool


class BrowseResponse(BaseModel):
    current: str
    parent: str | None
    entries: list[FsEntry]


@router.get("/browse", response_model=BrowseResponse)
async def browse_directory(
    path: str = Query(default="", description="Directory path to browse"),
) -> BrowseResponse:
    if not path:
        path = str(Path.home())

    resolved = Path(path).resolve()

    if not resolved.is_absolute():
        raise HTTPException(400, "Only absolute paths are allowed")

    if not resolved.exists():
        raise HTTPException(404, f"Path does not exist: {resolved}")

    if not resolved.is_dir():
        raise HTTPException(400, f"Path is not a directory: {resolved}")

    parent = str(resolved.parent) if resolved != resolved.parent else None

    entries: list[FsEntry] = []
    try:
        for entry in sorted(resolved.iterdir(), key=lambda e: e.name.lower()):
            if entry.name.startswith("."):
                continue
            try:
                is_dir = entry.is_dir()
            except (PermissionError, OSError):
                continue
            if is_dir:
                entries.append(FsEntry(name=entry.name, path=str(entry), is_dir=True))
    except PermissionError:
        raise HTTPException(403, f"Permission denied: {resolved}") from None

    return BrowseResponse(current=str(resolved), parent=parent, entries=entries)
