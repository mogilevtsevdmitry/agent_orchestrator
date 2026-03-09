"""Sequential Execution Engine."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from libs.domain.db.models import (
    ArtifactModel,
    EventModel,
    LedgerEventModel,
    RunModel,
    StepModel,
)
from libs.domain.enums import EventType, RunStatus, StepStatus
from libs.domain.schemas import AgentSchema, StepSchema
from libs.engine.context_builder import ContextBuilder
from libs.engine.state_machine import RunStateMachine, StepStateMachine
from libs.observability.events import EventEmitter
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

        try:
            for step_model in steps:
                # Activate step
                StepStateMachine.validate_transition(StepStatus(step_model.status), StepStatus.READY)
                step_model.status = StepStatus.READY
                StepStateMachine.validate_transition(StepStatus(step_model.status), StepStatus.RUNNING)
                step_model.status = StepStatus.RUNNING
                step_model.started_at = datetime.now(UTC)
                await self.session.flush()

                emitter.emit(EventType.STEP_STARTED, run_id=run_id, step_id=step_model.id)

                # Resolve agent
                agent = agents.get(step_model.agent_name)
                if not agent:
                    step_model.status = StepStatus.FAILED
                    step_model.error = f"Agent '{step_model.agent_name}' not found"
                    emitter.emit(
                        EventType.STEP_FAILED,
                        run_id=run_id,
                        step_id=step_model.id,
                        payload={"error": step_model.error},
                    )
                    raise ExecutionError(step_model.error)

                # Build context and call LLM
                step_schema = StepSchema(
                    id=step_model.id,
                    run_id=run_id,
                    agent_name=step_model.agent_name,
                    instruction=step_model.instruction,
                )
                messages = self.context_builder.build(agent, step_schema, prior_outputs)

                try:
                    response = await self.llm.complete(
                        messages=messages,
                        model=agent.model_profile.model_name,
                        temperature=agent.model_profile.temperature,
                        max_tokens=agent.model_profile.max_tokens,
                    )
                except LLMError as e:
                    step_model.status = StepStatus.FAILED
                    step_model.error = str(e)
                    step_model.completed_at = datetime.now(UTC)
                    emitter.emit(
                        EventType.STEP_FAILED,
                        run_id=run_id,
                        step_id=step_model.id,
                        payload={"error": str(e)},
                    )
                    raise ExecutionError(str(e)) from e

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

                # Complete step
                step_model.status = StepStatus.COMPLETED
                step_model.output_data = {"content": response.content}  # type: ignore[assignment]
                step_model.completed_at = datetime.now(UTC)
                emitter.emit(EventType.STEP_COMPLETED, run_id=run_id, step_id=step_model.id)

                prior_outputs.append(response.content)

            # All steps completed
            run.status = RunStatus.COMPLETED
            run.finished_at = datetime.now(UTC)
            emitter.emit(EventType.RUN_STATUS_CHANGED, run_id=run_id, payload={"status": "completed"})

        except ExecutionError:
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


class ExecutionError(Exception):
    """Error during step execution."""


def _uuid() -> str:
    import uuid

    return str(uuid.uuid4())
