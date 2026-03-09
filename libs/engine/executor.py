"""Sequential Execution Engine."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from libs.billing.budget import BudgetAlertLevel, BudgetGuard
from libs.domain.db.models import (
    ApprovalModel,
    ArtifactModel,
    EventModel,
    LedgerEventModel,
    RunModel,
    StepModel,
)
from libs.domain.enums import ApprovalStatus, EventType, RunStatus, StepStatus, StepType
from libs.domain.schemas import AgentSchema, StepSchema
from libs.engine.approval import ApprovalService
from libs.engine.context_builder import ContextBuilder
from libs.engine.state_machine import RunStateMachine, StepStateMachine
from libs.observability.events import EventEmitter
from libs.policies.engine import PolicyEngine, SpendLimitPolicy
from libs.runtime.llm_models import LLMError
from libs.runtime.llm_service import LLMService


class SequentialExecutor:
    """Executes pipeline steps sequentially."""

    def __init__(
        self,
        session: AsyncSession,
        llm_service: LLMService,
        context_builder: ContextBuilder | None = None,
    ) -> None:
        self.session = session
        self.llm = llm_service
        self.context_builder = context_builder or ContextBuilder()

    async def execute_run(self, run_id: str, agents: dict[str, AgentSchema]) -> None:
        """Execute all steps of a run sequentially."""
        emitter = EventEmitter()

        run = await self._get_run(run_id)
        if not run:
            return

        # Transition: created → ready → running (or ready → running if already queued)
        current_status = RunStatus(run.status)
        if current_status == RunStatus.CREATED:
            RunStateMachine.validate_transition(current_status, RunStatus.READY)
            run.status = RunStatus.READY
            current_status = RunStatus.READY

        RunStateMachine.validate_transition(RunStatus(run.status), RunStatus.RUNNING)
        run.status = RunStatus.RUNNING
        run.started_at = datetime.now(UTC)
        emitter.emit(EventType.RUN_STATUS_CHANGED, run_id=run_id, payload={"status": "running"})

        # Get all steps ordered
        steps = await self._get_steps(run_id)
        prior_outputs: list[str] = []
        budget_guard = self._build_budget_guard(run)
        approval_service = ApprovalService(self.session)
        if budget_guard:
            spent = await self._get_run_spent(run_id)
            if spent > 0:
                budget_guard.record_cost(spent)

        try:
            for step_model in steps:
                step_status = StepStatus(step_model.status)
                if step_status == StepStatus.COMPLETED:
                    content = (step_model.output_data or {}).get("content")
                    if isinstance(content, str) and content:
                        prior_outputs.append(content)
                    continue

                if step_model.step_type == StepType.APPROVAL_GATE:
                    gate_state = await self._handle_approval_gate(
                        step_model=step_model,
                        run=run,
                        emitter=emitter,
                        approval_service=approval_service,
                    )
                    if gate_state == "paused":
                        break
                    if gate_state == "failed":
                        raise ExecutionError(step_model.error or "Approval gate failed")
                    prior_outputs.append("Approval gate passed")
                    continue

                # Activate step
                self._activate_step(step_model)
                step_model.status = StepStatus.RUNNING
                step_model.started_at = datetime.now(UTC)
                await self.session.flush()

                emitter.emit(EventType.STEP_STARTED, run_id=run_id, step_id=step_model.id)

                # Resolve agent
                agent = agents.get(step_model.agent_name)
                if not agent:
                    self._mark_step_failed(
                        step_model=step_model,
                        run_id=run_id,
                        emitter=emitter,
                        error=f"Agent '{step_model.agent_name}' not found",
                    )
                    raise ExecutionError(step_model.error or "Agent not found")

                policy_engine = self._build_policy_engine(agent)

                # Build context and call LLM
                step_schema = StepSchema(
                    id=step_model.id,
                    run_id=run_id,
                    agent_name=step_model.agent_name,
                    instruction=step_model.instruction,
                )
                knowledge_context = await self._retrieve_knowledge_context(
                    run=run,
                    step_model=step_model,
                    agent=agent,
                )
                messages = self.context_builder.build(
                    agent,
                    step_schema,
                    prior_outputs,
                    knowledge_snippets=knowledge_context["snippets"],
                )
                if knowledge_context["chunk_ids"]:
                    step_model.input_data = {
                        **(step_model.input_data or {}),
                        "knowledge_chunk_ids": knowledge_context["chunk_ids"],
                    }

                try:
                    response = await self.llm.complete(
                        messages=messages,
                        model=agent.model_profile.model_name,
                        temperature=agent.model_profile.temperature,
                        max_tokens=agent.model_profile.max_tokens,
                    )
                except LLMError as e:
                    self._mark_step_failed(
                        step_model=step_model,
                        run_id=run_id,
                        emitter=emitter,
                        error=str(e),
                    )
                    raise ExecutionError(str(e)) from e

                post_policy = policy_engine.post_check(
                    {
                        "tokens_out": response.usage.tokens_out,
                        "cost": response.usage.cost,
                    }
                )
                if not post_policy.allowed:
                    self._mark_step_failed(
                        step_model=step_model,
                        run_id=run_id,
                        emitter=emitter,
                        error="; ".join(post_policy.violations),
                    )
                    raise ExecutionError(step_model.error or "Policy check failed")

                # Record LLM usage
                emitter.emit(
                    EventType.LLM_INVOKED,
                    run_id=run_id,
                    step_id=step_model.id,
                    payload={
                        "model": response.model,
                        "tokens_in": response.usage.tokens_in,
                        "tokens_out": response.usage.tokens_out,
                        "cost": response.usage.cost,
                    },
                )

                # Save ledger event
                ledger = LedgerEventModel(
                    id=_uuid(),
                    run_id=run_id,
                    step_id=step_model.id,
                    tokens_in=response.usage.tokens_in,
                    tokens_out=response.usage.tokens_out,
                    cost=response.usage.cost,
                    provider=response.usage.provider,
                    model=response.usage.model,
                )
                self.session.add(ledger)

                # Save artifact
                artifact = ArtifactModel(
                    id=_uuid(),
                    step_id=step_model.id,
                    run_id=run_id,
                    path=f"runs/{run_id}/steps/{step_model.id}/output.md",
                    mime_type="text/markdown",
                    size_bytes=len(response.content.encode()),
                )
                self.session.add(artifact)
                emitter.emit(EventType.ARTIFACT_CREATED, run_id=run_id, step_id=step_model.id)

                if budget_guard:
                    budget_status = budget_guard.record_cost(response.usage.cost)
                    if budget_status.alert_level == BudgetAlertLevel.WARNING:
                        emitter.emit(
                            EventType.BUDGET_WARNING,
                            run_id=run_id,
                            step_id=step_model.id,
                            payload={"spent": budget_status.spent, "budget": budget_status.budget},
                        )
                    elif budget_status.alert_level == BudgetAlertLevel.CRITICAL:
                        emitter.emit(
                            EventType.BUDGET_WARNING,
                            run_id=run_id,
                            step_id=step_model.id,
                            payload={"spent": budget_status.spent, "budget": budget_status.budget},
                        )
                    elif budget_status.alert_level == BudgetAlertLevel.EXCEEDED:
                        emitter.emit(
                            EventType.BUDGET_EXCEEDED,
                            run_id=run_id,
                            step_id=step_model.id,
                            payload={"spent": budget_status.spent, "budget": budget_status.budget},
                        )
                        self._mark_step_failed(
                            step_model=step_model,
                            run_id=run_id,
                            emitter=emitter,
                            error="Run budget exceeded",
                        )
                        raise ExecutionError("Run budget exceeded")

                # Complete step
                step_model.status = StepStatus.COMPLETED
                step_model.output_data = {"content": response.content}  # type: ignore[assignment]
                step_model.completed_at = datetime.now(UTC)
                emitter.emit(EventType.STEP_COMPLETED, run_id=run_id, step_id=step_model.id)

                prior_outputs.append(response.content)

            # All steps completed
            if run.status == RunStatus.RUNNING:
                run.status = RunStatus.COMPLETED
                run.finished_at = datetime.now(UTC)
                emitter.emit(EventType.RUN_STATUS_CHANGED, run_id=run_id, payload={"status": "completed"})

        except ExecutionError:
            if run.status != RunStatus.PAUSED:
                run.status = RunStatus.FAILED
                run.finished_at = datetime.now(UTC)
                emitter.emit(EventType.RUN_STATUS_CHANGED, run_id=run_id, payload={"status": "failed"})

        # Persist all events
        for event in emitter.events:
            self.session.add(
                EventModel(
                    id=event.id,
                    event_type=event.event_type,
                    run_id=event.run_id,
                    step_id=event.step_id,
                    payload=event.payload,
                    correlation_id=event.correlation_id,
                    timestamp=event.timestamp,
                )
            )

        run.updated_at = datetime.now(UTC)
        await self.session.commit()

    async def _get_run(self, run_id: str) -> RunModel | None:
        result = await self.session.execute(select(RunModel).where(RunModel.id == run_id))
        return result.scalar_one_or_none()

    async def _get_steps(self, run_id: str) -> list[StepModel]:
        result = await self.session.execute(
            select(StepModel).where(StepModel.run_id == run_id).order_by(StepModel.order)
        )
        return list(result.scalars().all())

    async def _get_run_spent(self, run_id: str) -> float:
        result = await self.session.execute(
            select(LedgerEventModel).where(LedgerEventModel.run_id == run_id)
        )
        return float(sum((event.cost or 0.0) for event in result.scalars().all()))

    def _activate_step(self, step_model: StepModel) -> None:
        status = StepStatus(step_model.status)
        if status == StepStatus.PENDING:
            StepStateMachine.validate_transition(status, StepStatus.READY)
            step_model.status = StepStatus.READY
            status = StepStatus.READY
        elif status == StepStatus.FAILED:
            StepStateMachine.validate_transition(status, StepStatus.READY)
            step_model.status = StepStatus.READY
            status = StepStatus.READY

        StepStateMachine.validate_transition(StepStatus(step_model.status), StepStatus.RUNNING)

    def _build_policy_engine(self, agent: AgentSchema) -> PolicyEngine:
        engine = PolicyEngine()
        max_tokens = int(agent.policies.get("max_tokens_per_step", 0))
        max_cost = float(agent.policies.get("max_cost_per_step", 0.0))
        if max_tokens or max_cost:
            engine.add_rule(SpendLimitPolicy(max_tokens=max_tokens, max_cost=max_cost))
        return engine

    def _build_budget_guard(self, run: RunModel) -> BudgetGuard | None:
        raw = (run.config or {}).get("budget_limit", 0)
        try:
            limit = float(raw)
        except (TypeError, ValueError):
            limit = 0.0
        if limit <= 0:
            return None
        return BudgetGuard(budget=limit)

    def _mark_step_failed(
        self,
        step_model: StepModel,
        run_id: str,
        emitter: EventEmitter,
        error: str,
    ) -> None:
        step_model.status = StepStatus.FAILED
        step_model.error = error
        step_model.completed_at = datetime.now(UTC)
        emitter.emit(
            EventType.STEP_FAILED,
            run_id=run_id,
            step_id=step_model.id,
            payload={"error": error},
        )

    async def _handle_approval_gate(
        self,
        step_model: StepModel,
        run: RunModel,
        emitter: EventEmitter,
        approval_service: ApprovalService,
    ) -> str:
        run_id = run.id
        approval = await self._get_latest_approval(step_model.id)

        if not approval:
            await approval_service.create_approval(step_id=step_model.id, run_id=run_id)
            step_model.status = StepStatus.PAUSED
            run.status = RunStatus.PAUSED
            emitter.emit(EventType.APPROVAL_REQUESTED, run_id=run_id, step_id=step_model.id)
            emitter.emit(EventType.RUN_STATUS_CHANGED, run_id=run_id, payload={"status": "paused"})
            return "paused"

        if approval.status == ApprovalStatus.PENDING:
            step_model.status = StepStatus.PAUSED
            run.status = RunStatus.PAUSED
            emitter.emit(EventType.RUN_STATUS_CHANGED, run_id=run_id, payload={"status": "paused"})
            return "paused"

        if approval.status == ApprovalStatus.APPROVED:
            step_model.status = StepStatus.COMPLETED
            step_model.completed_at = datetime.now(UTC)
            emitter.emit(
                EventType.APPROVAL_DECIDED,
                run_id=run_id,
                step_id=step_model.id,
                payload={"status": approval.status, "reviewer": approval.reviewer},
            )
            emitter.emit(EventType.STEP_COMPLETED, run_id=run_id, step_id=step_model.id)
            return "approved"

        step_model.status = StepStatus.FAILED
        step_model.error = f"Approval {approval.status}"
        step_model.completed_at = datetime.now(UTC)
        emitter.emit(
            EventType.APPROVAL_DECIDED,
            run_id=run_id,
            step_id=step_model.id,
            payload={"status": approval.status, "reviewer": approval.reviewer},
        )
        emitter.emit(
            EventType.STEP_FAILED,
            run_id=run_id,
            step_id=step_model.id,
            payload={"error": step_model.error},
        )
        return "failed"

    async def _get_latest_approval(self, step_id: str) -> ApprovalModel | None:
        result = await self.session.execute(
            select(ApprovalModel)
            .where(ApprovalModel.step_id == step_id)
            .order_by(ApprovalModel.created_at.desc())
        )
        return result.scalars().first()

    async def _retrieve_knowledge_context(
        self,
        run: RunModel,
        step_model: StepModel,
        agent: AgentSchema,
    ) -> dict[str, list[str]]:
        cfg = (run.config or {}).get("knowledge") or {}
        if not isinstance(cfg, dict) or not cfg.get("enabled"):
            return {"snippets": [], "chunk_ids": []}

        from libs.knowledge.service import KnowledgeService

        service = KnowledgeService(self.session)
        source_ids_raw = cfg.get("source_ids", [])
        source_ids = [str(sid) for sid in source_ids_raw] if isinstance(source_ids_raw, list) else []
        top_k = int(cfg.get("top_k", 5))
        query = str(cfg.get("query", step_model.instruction))

        result = await service.retrieve(
            query_text=query,
            workspace_id=run.workspace_id,
            run_id=run.id,
            step_id=step_model.id,
            agent_id=agent.id,
            top_k=top_k,
            source_ids=source_ids,
            autocommit=False,
        )
        snippets = [str(chunk["content"]) for chunk in result["chunks"] if chunk.get("content")]
        chunk_ids = [str(chunk["id"]) for chunk in result["chunks"] if chunk.get("id")]
        return {"snippets": snippets, "chunk_ids": chunk_ids}


class ExecutionError(Exception):
    """Error during step execution."""


def _uuid() -> str:
    import uuid

    return str(uuid.uuid4())
