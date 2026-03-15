from enum import StrEnum


class RunStatus(StrEnum):
    CREATED = "created"
    PLANNING = "planning"
    READY = "ready"
    RUNNING = "running"
    NEEDS_CLARIFICATION = "needs_clarification"
    COMPLETED = "completed"
    FAILED = "failed"
    PAUSED = "paused"
    CANCELLED = "cancelled"


class WorkItemStatus(StrEnum):
    PENDING = "pending"
    READY = "ready"
    IN_PROGRESS = "in_progress"
    BLOCKED = "blocked"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class StepStatus(StrEnum):
    PENDING = "pending"
    READY = "ready"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    PAUSED = "paused"


class StepType(StrEnum):
    AGENT_STEP = "agent_step"
    APPROVAL_GATE = "approval_gate"
    CONDITION = "condition"
    MERGE = "merge"
    DELAY = "delay"
    TERMINAL = "terminal"


class ApprovalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"


class WorkspaceStatus(StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class ProviderType(StrEnum):
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    OPENROUTER = "openrouter"
    OLLAMA = "ollama"
    CLAUDE_CLI = "claude_cli"
    CUSTOM = "custom"


class AuthMode(StrEnum):
    API_KEY = "api_key"
    NONE = "none"
    OAUTH = "oauth"


class HealthStatus(StrEnum):
    HEALTHY = "healthy"
    UNHEALTHY = "unhealthy"
    UNKNOWN = "unknown"


class FileScope(StrEnum):
    NONE = "none"
    WORKSPACE_ONLY = "workspace_only"
    ALLOWED_DIRS = "allowed_dirs"


class WriteScope(StrEnum):
    NONE = "none"
    ARTIFACTS_ONLY = "artifacts_only"
    ALLOWED_DIRS = "allowed_dirs"


class NetworkMode(StrEnum):
    DENIED = "denied"
    WHITELIST_ONLY = "whitelist_only"


class ToolMode(StrEnum):
    NONE = "none"
    WHITELIST_ONLY = "whitelist_only"


class LogLevel(StrEnum):
    DEBUG = "debug"
    INFO = "info"
    WARN = "warn"
    ERROR = "error"


class KnowledgeSourceType(StrEnum):
    LOCAL_DIRECTORY = "local_directory"
    LOCAL_FILE = "local_file"
    GIT_REPO = "git_repo"
    WEB_SOURCE = "web_source"
    DATABASE_EXPORT = "database_export"
    ARTIFACT_SOURCE = "artifact_source"


class KnowledgeSourceStatus(StrEnum):
    DRAFT = "draft"
    VALID = "valid"
    INVALID = "invalid"
    INDEXING = "indexing"
    INDEXED = "indexed"
    ERROR = "error"
    DISABLED = "disabled"


class SyncMode(StrEnum):
    MANUAL = "manual"
    ON_SCAN = "on_scan"
    SCHEDULED = "scheduled"


class DocumentStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    INDEXED = "indexed"
    FAILED = "failed"
    SKIPPED = "skipped"
    DELETED = "deleted"


class EmbeddingStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class IngestionJobType(StrEnum):
    VALIDATE = "validate"
    SCAN_ONLY = "scan_only"
    FULL_INDEX = "full_index"
    INCREMENTAL_INDEX = "incremental_index"
    REINDEX_SOURCE = "reindex_source"
    REINDEX_DOCUMENT = "reindex_document"


class IngestionJobStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    PARTIAL_FAILURE = "partial_failure"
    FAILED = "failed"
    CANCELLED = "cancelled"


class SearchMode(StrEnum):
    SEMANTIC = "semantic"
    KEYWORD = "keyword"
    HYBRID = "hybrid"


class SourceScopeMode(StrEnum):
    WORKSPACE = "workspace"
    SELECTED = "selected"
    ALL = "all"


class DiversityMode(StrEnum):
    BALANCED = "balanced"
    STRICT = "strict"
    NONE = "none"


class ChunkPriority(StrEnum):
    RELEVANCE = "relevance"
    RECENCY = "recency"
    SOURCE_PRIORITY = "source_priority"


class ArtifactsAccessMode(StrEnum):
    NONE = "none"
    READ_ONLY = "read_only"
    FULL = "full"


class EventType(StrEnum):
    RUN_CREATED = "run_created"
    RUN_STATUS_CHANGED = "run_status_changed"
    PIPELINE_GENERATED = "pipeline_generated"
    STEP_STARTED = "step_started"
    STEP_COMPLETED = "step_completed"
    STEP_FAILED = "step_failed"
    ACTION_STARTED = "action_started"
    ACTION_COMPLETED = "action_completed"
    ACTION_FAILED = "action_failed"
    LLM_INVOKED = "llm_invoked"
    ARTIFACT_CREATED = "artifact_created"
    APPROVAL_REQUESTED = "approval_requested"
    APPROVAL_DECIDED = "approval_decided"
    RATE_LIMIT_DETECTED = "rate_limit_detected"
    BUDGET_WARNING = "budget_warning"
    BUDGET_EXCEEDED = "budget_exceeded"


class DecisionType(StrEnum):
    TASK_INTERPRETATION = "task_interpretation"
    AGENT_SELECTION = "agent_selection"
    PIPELINE_GENERATION = "pipeline_generation"
    TOOL_SELECTION = "tool_selection"
    APPROVAL_REQUIRED = "approval_required"
    RETRY_DECISION = "retry_decision"
    REPLAN_DECISION = "replan_decision"
    COMPLETION_ASSESSMENT = "completion_assessment"


class AutonomyMode(StrEnum):
    MANUAL = "manual"
    ASSISTED = "assisted"
    AUTONOMOUS = "autonomous"


class RiskLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"
