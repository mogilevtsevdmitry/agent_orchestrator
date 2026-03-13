"""Schemas for agent knowledge profiles and managed retrieval."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class CreateAgentKnowledgeProfileRequest(BaseModel):
    name: str
    description: str = ""
    allowed_source_ids_json: list[str] = Field(default_factory=list)
    allowed_source_types_json: list[str] = Field(default_factory=list)
    retrieval_profile_id: str | None = None
    context_build_profile_id: str | None = None
    artifacts_access_mode: str = "none"
    can_trigger_reindex: bool = False


class UpdateAgentKnowledgeProfileRequest(BaseModel):
    name: str | None = None
    description: str | None = None
    allowed_source_ids_json: list[str] | None = None
    allowed_source_types_json: list[str] | None = None
    retrieval_profile_id: str | None = None
    context_build_profile_id: str | None = None
    artifacts_access_mode: str | None = None
    can_trigger_reindex: bool | None = None


class AgentKnowledgeProfileResponse(BaseModel):
    id: str
    name: str
    slug: str
    description: str = ""
    allowed_source_ids_json: list[str] = []
    allowed_source_types_json: list[str] = []
    retrieval_profile_id: str | None = None
    context_build_profile_id: str | None = None
    artifacts_access_mode: str = "none"
    can_trigger_reindex: bool = False
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ManagedKnowledgeRetrieveRequest(BaseModel):
    query_text: str
    workspace_id: str | None = None
    run_id: str | None = None
    step_id: str | None = None
    agent_id: str | None = None
    top_k: int = 5
    source_ids: list[str] = Field(default_factory=list)
    retrieval_profile_id: str | None = None
    knowledge_profile_id: str | None = None


class ManagedRetrievalChunkResponse(BaseModel):
    id: str
    document_id: str
    source_id: str
    content: str
    token_count: int = 0
    char_count: int = 0
    score: int = 0


class ManagedKnowledgeRetrieveResponse(BaseModel):
    log_id: str
    query_text: str
    retrieval_profile_id: str | None = None
    knowledge_profile_id: str | None = None
    latency_ms: int = 0
    selected_count: int = 0
    estimated_context_tokens: int = 0
    truncated: bool = False
    chunks: list[ManagedRetrievalChunkResponse] = []
