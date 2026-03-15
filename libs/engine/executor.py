"""Sequential Execution Engine."""

from __future__ import annotations

import asyncio
import base64
import json
import re
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar
from urllib.parse import quote

import httpx
from sqlalchemy import select

from libs.billing.budget import BudgetAlertLevel, BudgetGuard
from libs.domain.config import get_settings
from libs.domain.db.models import (
    ApprovalModel,
    ArtifactModel,
    DecisionTraceModel,
    EventModel,
    GitHubConnectionModel,
    LedgerEventModel,
    LogEventModel,
    PipelineNodeExecutionModel,
    PipelineTransitionHistoryModel,
    RunModel,
    StepModel,
    WorkspaceModel,
)
from libs.domain.enums import (
    ApprovalStatus,
    AutonomyMode,
    DecisionType,
    EventType,
    RiskLevel,
    RunStatus,
    StepStatus,
    StepType,
)
from libs.domain.schemas import AgentSchema, StepSchema
from libs.domain.task_intent import classify_task_intent
from libs.engine.approval import ApprovalService
from libs.engine.context_builder import ContextBuilder
from libs.engine.policy_gate import ActionApprovalRequired, RuntimeActionPolicyGate
from libs.engine.state_machine import RunStateMachine, StepStateMachine
from libs.observability.decisions import DecisionEmitter
from libs.observability.events import EventEmitter
from libs.policies.engine import PolicyEngine, SpendLimitPolicy
from libs.providers.service import ProviderService
from libs.runtime.llm_models import LLMError, LLMMessage

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from libs.runtime.llm_service import LLMService


class SequentialExecutor:
    """Executes pipeline steps sequentially."""

    GOVERNANCE_AGENT_NAMES: ClassVar[set[str]] = {
        "business architect",
        "tech lead",
    }

    def __init__(
        self,
        session: AsyncSession,
        llm_service: LLMService,
        context_builder: ContextBuilder | None = None,
    ) -> None:
        self.session = session
        self.llm = llm_service
        self.context_builder = context_builder or ContextBuilder()
        self._policy_gate = RuntimeActionPolicyGate(
            session=session,
            resolve_workspace_path=lambda **kwargs: self._resolve_workspace_path(**kwargs),
            redact_action_payload=lambda action: self._redact_action_payload(action),
            action_signature=lambda action_type, action: self._action_signature(action_type, action),
        )

    def _build_decision_emitter(self, run: RunModel) -> DecisionEmitter:
        config = run.config if isinstance(run.config, dict) else {}
        mode_str = config.get("autonomy_mode", "assisted")
        try:
            autonomy = AutonomyMode(mode_str)
        except ValueError:
            autonomy = AutonomyMode.ASSISTED
        return DecisionEmitter(run_id=run.id, autonomy_mode=autonomy)

    async def execute_run(self, run_id: str, agents: dict[str, AgentSchema]) -> None:
        """Execute all steps of a run."""
        emitter = EventEmitter()

        run = await self._get_run(run_id)
        if not run:
            return

        decision_emitter = self._build_decision_emitter(run)

        await self._transition_run_to_running(run=run, emitter=emitter)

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
            if self._is_graph_pipeline(run):
                await self._execute_graph_pipeline(
                    run=run,
                    agents=agents,
                    emitter=emitter,
                    approval_service=approval_service,
                    budget_guard=budget_guard,
                    max_nodes=1,
                )
            else:
                await self._execute_linear_pipeline(
                    run=run,
                    steps=steps,
                    agents=agents,
                    emitter=emitter,
                    approval_service=approval_service,
                    budget_guard=budget_guard,
                    prior_outputs=prior_outputs,
                )

            # All steps completed
            if run.status == RunStatus.RUNNING:
                if self._is_graph_pipeline(run):
                    if self._get_graph_runtime_current_node(run) is None:
                        self._set_graph_runtime_current_node(run, None)
                        run.status = RunStatus.COMPLETED
                        run.finished_at = datetime.now(UTC)
                        emitter.emit(
                            EventType.RUN_STATUS_CHANGED,
                            run_id=run_id,
                            payload={"status": "completed"},
                        )
                else:
                    run.status = RunStatus.COMPLETED
                    run.finished_at = datetime.now(UTC)
                    emitter.emit(EventType.RUN_STATUS_CHANGED, run_id=run_id, payload={"status": "completed"})

            if run.status == RunStatus.COMPLETED:
                decision_emitter.emit(
                    DecisionType.COMPLETION_ASSESSMENT,
                    summary="Run completed successfully",
                    reasoning="All pipeline steps executed without errors",
                    confidence=1.0,
                    risk_level=RiskLevel.LOW,
                )

        except ExecutionError as exc:
            if run.status not in (RunStatus.PAUSED, RunStatus.NEEDS_CLARIFICATION, RunStatus.CANCELLED):
                error_message = str(exc) or "Execution failed"
                run.status = RunStatus.FAILED
                run.error = error_message
                run.finished_at = datetime.now(UTC)
                emitter.emit(
                    EventType.RUN_STATUS_CHANGED,
                    run_id=run_id,
                    payload={"status": "failed", "error": error_message},
                )
                decision_emitter.emit(
                    DecisionType.COMPLETION_ASSESSMENT,
                    summary="Run failed due to execution error",
                    reasoning=error_message,
                    risk_level=RiskLevel.HIGH,
                )
        except Exception as exc:
            if run.status not in (RunStatus.PAUSED, RunStatus.NEEDS_CLARIFICATION, RunStatus.CANCELLED):
                error_message = str(exc) or "Execution failed"
                run.status = RunStatus.FAILED
                run.error = error_message
                run.finished_at = datetime.now(UTC)
                emitter.emit(
                    EventType.RUN_STATUS_CHANGED,
                    run_id=run_id,
                    payload={"status": "failed", "error": error_message},
                )
                decision_emitter.emit(
                    DecisionType.COMPLETION_ASSESSMENT,
                    summary="Run failed due to unexpected error",
                    reasoning=error_message,
                    risk_level=RiskLevel.CRITICAL,
                )

        run.updated_at = datetime.now(UTC)
        await self._persist_emitted_events(emitter=emitter, run_id=run_id)
        await self._persist_emitted_decisions(decision_emitter=decision_emitter)

    async def execute_step(self, run_id: str, step_id: str, agents: dict[str, AgentSchema]) -> None:
        """Execute a single linear step without replaying the whole run."""
        emitter = EventEmitter()
        run = await self._get_run(run_id)
        if not run:
            return
        decision_emitter = self._build_decision_emitter(run)
        if self._is_graph_pipeline(run):
            raise ExecutionError("Step-level execution is not supported for graph pipelines")

        step_model = await self._get_step(run_id, step_id)
        if not step_model or StepStatus(step_model.status) == StepStatus.COMPLETED:
            return

        budget_guard = self._build_budget_guard(run)
        approval_service = ApprovalService(self.session)
        if budget_guard:
            spent = await self._get_run_spent(run_id)
            if spent > 0:
                budget_guard.record_cost(spent)

        prior_outputs = await self._get_completed_step_contents(run_id, before_order=step_model.order)

        try:
            if await self._has_incomplete_predecessors(run_id=run_id, step_model=step_model):
                raise ExecutionError("Cannot execute step while earlier steps are still incomplete")

            await self._transition_run_to_running(run=run, emitter=emitter)
            await self._sync_external_run_state(run)
            if run.status in (RunStatus.PAUSED, RunStatus.NEEDS_CLARIFICATION, RunStatus.CANCELLED):
                return

            if step_model.step_type == StepType.APPROVAL_GATE:
                gate_state = await self._handle_approval_gate(
                    step_model=step_model,
                    run=run,
                    emitter=emitter,
                    approval_service=approval_service,
                )
                if gate_state == "failed":
                    raise ExecutionError(step_model.error or "Approval gate failed")
            else:
                content = await self._execute_agent_step(
                    run=run,
                    step_model=step_model,
                    agents=agents,
                    emitter=emitter,
                    prior_outputs=prior_outputs,
                    budget_guard=budget_guard,
                    decision_emitter=decision_emitter,
                )
                prior_outputs.append(
                    self._render_step_output_for_context(
                        output_data=step_model.output_data if isinstance(step_model.output_data, dict) else {},
                        fallback_content=content,
                    )
                )

                governance_outcome = await self._apply_governance_step_outcome(
                    run=run,
                    step_model=step_model,
                    agents=agents,
                    emitter=emitter,
                )
                if governance_outcome != "paused":
                    execution_outcome = await self._apply_execution_step_outcome(
                        run=run,
                        step_model=step_model,
                        agents=agents,
                        emitter=emitter,
                    )
                    if execution_outcome != "paused":
                        await self._apply_validation_step_outcome(
                            run=run,
                            step_model=step_model,
                            agents=agents,
                            emitter=emitter,
                        )

            if run.status == RunStatus.RUNNING and not await self._has_incomplete_steps(run_id):
                run.status = RunStatus.COMPLETED
                run.finished_at = datetime.now(UTC)
                emitter.emit(EventType.RUN_STATUS_CHANGED, run_id=run_id, payload={"status": "completed"})

        except ExecutionError as exc:
            if run.status not in (RunStatus.PAUSED, RunStatus.NEEDS_CLARIFICATION, RunStatus.CANCELLED):
                error_message = str(exc) or "Execution failed"
                run.status = RunStatus.FAILED
                run.error = error_message
                run.finished_at = datetime.now(UTC)
                emitter.emit(
                    EventType.RUN_STATUS_CHANGED,
                    run_id=run_id,
                    payload={"status": "failed", "error": error_message},
                )
        except Exception as exc:
            if run.status not in (RunStatus.PAUSED, RunStatus.NEEDS_CLARIFICATION, RunStatus.CANCELLED):
                error_message = str(exc) or "Execution failed"
                run.status = RunStatus.FAILED
                run.error = error_message
                run.finished_at = datetime.now(UTC)
                emitter.emit(
                    EventType.RUN_STATUS_CHANGED,
                    run_id=run_id,
                    payload={"status": "failed", "error": error_message},
                )

        run.updated_at = datetime.now(UTC)
        await self._persist_emitted_events(emitter=emitter, run_id=run_id)
        await self._persist_emitted_decisions(decision_emitter=decision_emitter)

    async def _execute_linear_pipeline(
        self,
        *,
        run: RunModel,
        steps: list[StepModel],
        agents: dict[str, AgentSchema],
        emitter: EventEmitter,
        approval_service: ApprovalService,
        budget_guard: BudgetGuard | None,
        prior_outputs: list[str],
    ) -> None:
        processed_step_ids: set[str] = set()

        for step_model in steps:
            if StepStatus(step_model.status) == StepStatus.COMPLETED:
                output_data = step_model.output_data if isinstance(step_model.output_data, dict) else {}
                content = output_data.get("content")
                fallback = content if isinstance(content, str) else ""
                rendered = self._render_step_output_for_context(
                    output_data=output_data,
                    fallback_content=fallback,
                )
                if rendered:
                    prior_outputs.append(rendered)
                processed_step_ids.add(step_model.id)

        while True:
            await self._sync_external_run_state(run)
            if run.status in (RunStatus.PAUSED, RunStatus.NEEDS_CLARIFICATION, RunStatus.CANCELLED):
                break

            current_steps = await self._get_steps(run.id)
            step_model: StepModel | None = None
            for candidate in current_steps:
                if candidate.id in processed_step_ids:
                    continue
                if StepStatus(candidate.status) == StepStatus.COMPLETED:
                    output_data = candidate.output_data if isinstance(candidate.output_data, dict) else {}
                    content = output_data.get("content")
                    fallback = content if isinstance(content, str) else ""
                    rendered = self._render_step_output_for_context(
                        output_data=output_data,
                        fallback_content=fallback,
                    )
                    if rendered:
                        prior_outputs.append(rendered)
                    processed_step_ids.add(candidate.id)
                    continue
                step_model = candidate
                break

            if step_model is None:
                break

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
                processed_step_ids.add(step_model.id)
                continue

            content = await self._execute_agent_step(
                run=run,
                step_model=step_model,
                agents=agents,
                emitter=emitter,
                prior_outputs=prior_outputs,
                budget_guard=budget_guard,
            )
            prior_outputs.append(
                self._render_step_output_for_context(
                    output_data=step_model.output_data if isinstance(step_model.output_data, dict) else {},
                    fallback_content=content,
                )
            )
            processed_step_ids.add(step_model.id)

            governance_outcome = await self._apply_governance_step_outcome(
                run=run,
                step_model=step_model,
                agents=agents,
                emitter=emitter,
            )
            if governance_outcome == "paused":
                break

            execution_outcome = await self._apply_execution_step_outcome(
                run=run,
                step_model=step_model,
                agents=agents,
                emitter=emitter,
            )
            if execution_outcome == "paused":
                break

            validation_outcome = await self._apply_validation_step_outcome(
                run=run,
                step_model=step_model,
                agents=agents,
                emitter=emitter,
            )
            if validation_outcome == "paused":
                break

    async def _execute_graph_pipeline(
        self,
        *,
        run: RunModel,
        agents: dict[str, AgentSchema],
        emitter: EventEmitter,
        approval_service: ApprovalService,
        budget_guard: BudgetGuard | None,
        max_nodes: int | None = None,
    ) -> None:
        run_id = run.id
        pipeline = run.pipeline if isinstance(run.pipeline, dict) else {}
        nodes = pipeline.get("nodes", [])
        edges = pipeline.get("edges", [])

        if not isinstance(nodes, list) or not isinstance(edges, list):
            raise ExecutionError("Invalid pipeline graph payload")

        nodes_by_id = {
            str(node.get("id")): node
            for node in nodes
            if isinstance(node, dict) and node.get("id")
        }
        edges_by_source: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for edge in edges:
            if isinstance(edge, dict) and edge.get("source_node_id") and edge.get("target_node_id"):
                source = str(edge["source_node_id"])
                edges_by_source[source].append(edge)

        for source_edges in edges_by_source.values():
            source_edges.sort(key=lambda item: int(item.get("priority", 0) or 0))

        prior_outputs = await self._get_completed_step_contents(run_id)
        latest_node_execs = await self._get_latest_node_executions(run_id)
        step_outputs = {
            node_id: row.output_payload or {}
            for node_id, row in latest_node_execs.items()
            if row.status == StepStatus.COMPLETED
        }
        step_statuses = {node_id: row.status for node_id, row in latest_node_execs.items()}

        current_node_id = self._get_graph_runtime_current_node(run)
        if not current_node_id:
            current_node_id = str(pipeline.get("start_node_id") or "")
        if not current_node_id:
            for node in nodes:
                if isinstance(node, dict) and node.get("type") == "start":
                    current_node_id = str(node.get("id", ""))
                    break

        if not current_node_id or current_node_id not in nodes_by_id:
            raise ExecutionError("Graph pipeline has no valid start node")

        order = await self._next_step_order(run_id)
        max_transitions = self._graph_transition_limit(run, pipeline)
        same_false_limit = self._graph_same_condition_false_limit(run, pipeline)
        transition_count = self._get_graph_runtime_transition_count(run)
        previous_node_id = self._get_graph_runtime_previous_node(run)
        condition_last_signature = self._get_graph_runtime_condition_signatures(run)
        condition_repeat_count = self._get_graph_runtime_condition_repeat_counts(run)
        processed_nodes = 0

        while current_node_id:
            await self._sync_external_run_state(run)
            if run.status in (RunStatus.PAUSED, RunStatus.NEEDS_CLARIFICATION, RunStatus.CANCELLED):
                break

            if transition_count >= max_transitions:
                raise ExecutionError(
                    f"Graph transition limit exceeded ({max_transitions}); loop policy must stop the cycle"
                )
            self._set_graph_runtime_current_node(run, current_node_id)
            node = nodes_by_id.get(current_node_id)
            if not isinstance(node, dict):
                raise ExecutionError(f"Pipeline node '{current_node_id}' not found")

            node_type = str(node.get("type", "agent"))
            node_name = str(node.get("name", node_type))
            node_config = node.get("config_json") if isinstance(node.get("config_json"), dict) else {}
            outgoing = edges_by_source.get(current_node_id, [])

            if node_type == "start":
                await self._record_node_execution(
                    run_id=run_id,
                    node_id=current_node_id,
                    status=StepStatus.COMPLETED,
                    input_payload={"node_type": node_type, "name": node_name},
                    output_payload={"state": "started"},
                    error_payload={},
                )
                edge = self._pick_transition(outgoing, ["on_success", "fallback"])
                if not edge:
                    raise ExecutionError(f"Start node '{current_node_id}' has no valid outgoing edge")
                next_node_id = str(edge.get("target_node_id", ""))
                await self._record_transition(
                    run_id=run_id,
                    edge=edge,
                    from_node_id=current_node_id,
                    to_node_id=next_node_id,
                    reason="start",
                )
                transition_count += 1
                self._set_graph_runtime_transition_count(run, transition_count)
                previous_node_id = current_node_id
                self._set_graph_runtime_previous_node(run, previous_node_id)
                current_node_id = next_node_id
                self._set_graph_runtime_current_node(run, current_node_id)
                processed_nodes += 1
                if max_nodes is not None and processed_nodes >= max_nodes:
                    break
                continue

            if node_type == "end":
                result_type = str(node_config.get("result_type", "success")).strip().lower()
                await self._record_node_execution(
                    run_id=run_id,
                    node_id=current_node_id,
                    status=StepStatus.COMPLETED,
                    input_payload={"node_type": node_type, "name": node_name},
                    output_payload={"state": "ended", "result_type": result_type},
                    error_payload={},
                )
                if result_type == "failed":
                    run.status = RunStatus.FAILED
                    run.error = run.error or f"Pipeline ended in failure node '{node_name}'"
                    run.finished_at = datetime.now(UTC)
                    emitter.emit(
                        EventType.RUN_STATUS_CHANGED,
                        run_id=run_id,
                        payload={"status": "failed", "error": run.error},
                    )
                elif result_type == "cancelled":
                    run.status = RunStatus.CANCELLED
                    run.finished_at = datetime.now(UTC)
                    emitter.emit(
                        EventType.RUN_STATUS_CHANGED,
                        run_id=run_id,
                        payload={"status": "cancelled"},
                    )
                elif result_type == "paused_for_manual":
                    run.status = RunStatus.PAUSED
                    run.finished_at = None
                    emitter.emit(
                        EventType.RUN_STATUS_CHANGED,
                        run_id=run_id,
                        payload={"status": "paused"},
                    )
                self._set_graph_runtime_previous_node(run, current_node_id)
                self._set_graph_runtime_current_node(run, None)
                processed_nodes += 1
                break

            step_model = StepModel(
                id=_uuid(),
                run_id=run_id,
                agent_name=str(node_config.get("agent_name", "")),
                instruction=self._resolve_graph_step_instruction(
                    run_task=run.user_task,
                    instruction_template=node_config.get("instruction_template"),
                ),
                order=order,
                status=StepStatus.PENDING,
                step_type=self._node_type_to_step_type(node_type),
                input_data={
                    "node_id": current_node_id,
                    "node_type": node_type,
                    **self._build_run_execution_context(run),
                },
            )
            order += 1
            self.session.add(step_model)
            await self.session.flush()

            transition_candidates = ["on_success", "fallback"]
            transition_reason = "success"
            node_status = StepStatus.COMPLETED
            node_output: dict[str, Any] = {}
            node_error: dict[str, Any] = {}

            try:
                if node_type == "agent":
                    if not step_model.agent_name:
                        raise ExecutionError(f"Node '{current_node_id}' has no configured agent")
                    content = await self._execute_agent_step(
                        run=run,
                        step_model=step_model,
                        agents=agents,
                        emitter=emitter,
                        prior_outputs=prior_outputs,
                        budget_guard=budget_guard,
                    )
                    prior_outputs.append(
                        self._render_step_output_for_context(
                            output_data=step_model.output_data if isinstance(step_model.output_data, dict) else {},
                            fallback_content=content,
                        )
                    )
                    node_output = step_model.output_data or {"content": content}
                    step_outputs[current_node_id] = node_output
                    step_statuses[current_node_id] = StepStatus.COMPLETED

                elif node_type == "condition":
                    self._activate_step(step_model)
                    step_model.status = StepStatus.RUNNING
                    step_model.started_at = datetime.now(UTC)
                    emitter.emit(EventType.STEP_STARTED, run_id=run_id, step_id=step_model.id)

                    condition_result = self._evaluate_condition(
                        node_config=node_config,
                        run=run,
                        step_outputs=step_outputs,
                        step_statuses=step_statuses,
                        previous_node_id=previous_node_id,
                    )

                    previous_output = step_outputs.get(previous_node_id or "", {})
                    blocking_reason = None
                    if not condition_result:
                        blocking_reason = self._extract_manual_blocking_reason(previous_output)

                    if blocking_reason:
                        step_model.status = StepStatus.PAUSED
                        step_model.output_data = {  # type: ignore[assignment]
                            "result": False,
                            "blocked": True,
                            "blocking_reason": blocking_reason,
                        }
                        step_model.completed_at = None
                        step_outputs[current_node_id] = step_model.output_data or {}
                        step_statuses[current_node_id] = StepStatus.PAUSED
                        node_status = StepStatus.PAUSED
                        node_output = {
                            "result": False,
                            "blocked": True,
                            "blocking_reason": blocking_reason,
                        }
                        run.status = RunStatus.PAUSED
                        run.blocked_reason = blocking_reason[:2000]
                        emitter.emit(
                            EventType.RUN_STATUS_CHANGED,
                            run_id=run_id,
                            payload={"status": "paused", "blocked_reason": run.blocked_reason},
                        )
                    else:
                        step_model.status = StepStatus.COMPLETED
                        step_model.output_data = {"result": condition_result}  # type: ignore[assignment]
                        step_model.completed_at = datetime.now(UTC)
                        emitter.emit(EventType.STEP_COMPLETED, run_id=run_id, step_id=step_model.id)

                        step_outputs[current_node_id] = step_model.output_data or {}
                        step_statuses[current_node_id] = StepStatus.COMPLETED
                        transition_candidates = [
                            "on_condition_true" if condition_result else "on_condition_false",
                            "fallback",
                        ]
                        transition_reason = "condition_true" if condition_result else "condition_false"
                        node_output = {"result": condition_result}

                    if condition_result:
                        condition_last_signature.pop(current_node_id, None)
                        condition_repeat_count.pop(current_node_id, None)
                        self._set_graph_runtime_condition_state(
                            run,
                            signatures=condition_last_signature,
                            repeat_counts=condition_repeat_count,
                        )
                    elif not blocking_reason:
                        signature = self._condition_false_signature(previous_output)
                        if condition_last_signature.get(current_node_id) == signature:
                            condition_repeat_count[current_node_id] = (
                                condition_repeat_count.get(current_node_id, 1) + 1
                            )
                        else:
                            condition_last_signature[current_node_id] = signature
                            condition_repeat_count[current_node_id] = 1

                        if condition_repeat_count[current_node_id] >= same_false_limit:
                            comment = ""
                            if isinstance(previous_output, dict):
                                raw_comment = previous_output.get("comment")
                                if isinstance(raw_comment, str):
                                    comment = raw_comment.strip()
                            details = (
                                f" Last QA/comment: {comment[:240]}"
                                if comment
                                else ""
                            )
                            raise ExecutionError(
                                "Condition loop detected: repeated identical false result "
                                f"for node '{current_node_id}' {condition_repeat_count[current_node_id]} times."
                                f"{details}"
                            )
                        self._set_graph_runtime_condition_state(
                            run,
                            signatures=condition_last_signature,
                            repeat_counts=condition_repeat_count,
                        )

                elif node_type == "approval":
                    gate_state = await self._handle_approval_gate(
                        step_model=step_model,
                        run=run,
                        emitter=emitter,
                        approval_service=approval_service,
                    )
                    if gate_state == "paused":
                        node_status = StepStatus.PAUSED
                        step_statuses[current_node_id] = StepStatus.PAUSED
                        node_output = {"state": "paused"}
                    elif gate_state == "approved":
                        transition_candidates = ["on_approved", "fallback"]
                        transition_reason = "approved"
                        step_statuses[current_node_id] = StepStatus.COMPLETED
                        node_output = {"state": "approved"}
                    else:
                        node_status = StepStatus.FAILED
                        transition_candidates = ["on_rejected", "on_failure", "fallback"]
                        transition_reason = "rejected"
                        step_statuses[current_node_id] = StepStatus.FAILED
                        node_error = {"error": step_model.error or "approval_rejected"}

                else:
                    raise ExecutionError(f"Unsupported pipeline node type '{node_type}'")

            except ExecutionError as exc:
                if node_type == "agent":
                    if StepStatus(step_model.status) != StepStatus.FAILED:
                        self._mark_step_failed(
                            step_model=step_model,
                            run_id=run_id,
                            emitter=emitter,
                            error=str(exc),
                        )
                    node_status = StepStatus.FAILED
                    transition_candidates = ["on_failure", "fallback"]
                    transition_reason = "failure"
                    node_error = {"error": str(exc)}
                    step_statuses[current_node_id] = StepStatus.FAILED
                else:
                    raise

            await self._record_node_execution(
                run_id=run_id,
                node_id=current_node_id,
                status=node_status,
                agent_id=step_model.agent_id,
                input_payload=step_model.input_data or {},
                output_payload=node_output,
                error_payload=node_error,
            )

            if node_status == StepStatus.PAUSED:
                break

            if node_status == StepStatus.FAILED:
                failure = node_error.get("error") if isinstance(node_error, dict) else None
                if isinstance(failure, str) and failure.strip():
                    run.error = failure.strip()[:4000]

            edge = self._pick_transition(outgoing, transition_candidates)
            if not edge:
                if node_status == StepStatus.FAILED:
                    available_transitions = ", ".join(
                        sorted(
                            {
                                str(item.get("transition_type", ""))
                                for item in outgoing
                                if item.get("transition_type")
                            }
                        )
                    ) or "none"
                    base_error = step_model.error or "Pipeline step failed"
                    raise ExecutionError(
                        f"{base_error}. Node '{node_name}' ({current_node_id}) has no "
                        f"'on_failure' or 'fallback' transition. Available transitions: {available_transitions}"
                    )
                raise ExecutionError(
                    f"Node '{current_node_id}' has no valid outgoing transition for state '{transition_reason}'"
                )

            next_node_id = str(edge.get("target_node_id", ""))
            await self._record_transition(
                run_id=run_id,
                edge=edge,
                from_node_id=current_node_id,
                to_node_id=next_node_id,
                reason=transition_reason,
            )
            transition_count += 1
            self._set_graph_runtime_transition_count(run, transition_count)
            previous_node_id = current_node_id
            self._set_graph_runtime_previous_node(run, previous_node_id)
            current_node_id = next_node_id
            self._set_graph_runtime_current_node(run, current_node_id)
            processed_nodes += 1
            if max_nodes is not None and processed_nodes >= max_nodes:
                break

    async def _get_run(self, run_id: str) -> RunModel | None:
        result = await self.session.execute(select(RunModel).where(RunModel.id == run_id))
        return result.scalar_one_or_none()

    async def _get_steps(self, run_id: str) -> list[StepModel]:
        result = await self.session.execute(
            select(StepModel).where(StepModel.run_id == run_id).order_by(StepModel.order)
        )
        return list(result.scalars().all())

    async def _get_step(self, run_id: str, step_id: str) -> StepModel | None:
        result = await self.session.execute(
            select(StepModel).where(StepModel.run_id == run_id, StepModel.id == step_id)
        )
        return result.scalar_one_or_none()

    async def _get_run_spent(self, run_id: str) -> float:
        result = await self.session.execute(
            select(LedgerEventModel).where(LedgerEventModel.run_id == run_id)
        )
        return float(sum((event.cost or 0.0) for event in result.scalars().all()))

    async def _sync_external_run_state(self, run: RunModel) -> None:
        await self.session.refresh(run, attribute_names=["status", "blocked_reason", "updated_at"])

    async def _transition_run_to_running(self, *, run: RunModel, emitter: EventEmitter) -> None:
        current_status = RunStatus(run.status)
        if current_status == RunStatus.CREATED:
            RunStateMachine.validate_transition(current_status, RunStatus.READY)
            run.status = RunStatus.READY

        if RunStatus(run.status) != RunStatus.RUNNING:
            RunStateMachine.validate_transition(RunStatus(run.status), RunStatus.RUNNING)
            run.status = RunStatus.RUNNING
            run.started_at = run.started_at or datetime.now(UTC)
            emitter.emit(EventType.RUN_STATUS_CHANGED, run_id=run.id, payload={"status": "running"})
            await self.session.flush()
            await self.session.commit()

    async def _persist_emitted_events(self, *, emitter: EventEmitter, run_id: str) -> None:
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
            self.session.add(
                LogEventModel(
                    id=_uuid(),
                    run_id=event.run_id or run_id,
                    step_id=event.step_id,
                    level=self._event_to_log_level(event.event_type, event.payload or {}),
                    event_type=str(event.event_type),
                    message=self._event_to_log_message(event.event_type, event.payload or {}),
                    payload_json=event.payload or {},
                )
            )
        await self.session.commit()

    async def _persist_emitted_decisions(self, *, decision_emitter: DecisionEmitter) -> None:
        for d in decision_emitter.decisions:
            self.session.add(
                DecisionTraceModel(
                    id=d.id,
                    run_id=d.run_id,
                    step_id=d.step_id,
                    decision_type=d.decision_type,
                    summary=d.summary,
                    reasoning=d.reasoning,
                    alternatives=d.alternatives,
                    confidence=d.confidence,
                    risk_level=d.risk_level,
                    context=d.context,
                    autonomy_mode=d.autonomy_mode,
                    created_at=d.created_at,
                )
            )
        if decision_emitter.decisions:
            await self.session.commit()

    def _is_graph_pipeline(self, run: RunModel) -> bool:
        pipeline = run.pipeline
        if not isinstance(pipeline, dict):
            return False
        if pipeline.get("version") != "graph_v1":
            return False
        return isinstance(pipeline.get("nodes"), list) and isinstance(pipeline.get("edges"), list)

    async def _execute_agent_step(
        self,
        *,
        run: RunModel,
        step_model: StepModel,
        agents: dict[str, AgentSchema],
        emitter: EventEmitter,
        prior_outputs: list[str],
        budget_guard: BudgetGuard | None,
        decision_emitter: DecisionEmitter | None = None,
    ) -> str:
        run_id = run.id
        self._activate_step(step_model)
        step_model.status = StepStatus.RUNNING
        step_model.started_at = datetime.now(UTC)
        await self.session.flush()
        # Make the running step visible immediately in UI during long LLM calls.
        await self.session.commit()
        emitter.emit(EventType.STEP_STARTED, run_id=run_id, step_id=step_model.id)

        agent = agents.get(step_model.agent_name)
        if not agent:
            self._mark_step_failed(
                step_model=step_model,
                run_id=run_id,
                emitter=emitter,
                error=f"Agent '{step_model.agent_name}' not found",
            )
            raise ExecutionError(step_model.error or "Agent not found")
        step_model.agent_id = agent.id

        if decision_emitter:
            alternatives = [
                {"agent": name, "capabilities": a.capabilities}
                for name, a in agents.items()
                if name != step_model.agent_name
            ]
            decision_emitter.emit(
                DecisionType.AGENT_SELECTION,
                summary=f"Selected agent '{step_model.agent_name}' for step",
                reasoning=f"Agent '{step_model.agent_name}' assigned to execute: {step_model.instruction[:200]}",
                step_id=step_model.id,
                alternatives=alternatives[:5],
                confidence=0.9,
                risk_level=RiskLevel.LOW,
            )

        policy_engine = self._build_policy_engine(agent)
        step_schema = StepSchema(
            id=step_model.id,
            run_id=run_id,
            agent_name=step_model.agent_name,
            instruction=step_model.instruction,
            input_data=step_model.input_data or {},
        )
        knowledge_context = await self._retrieve_knowledge_context(
            run=run,
            step_model=step_model,
            agent=agent,
        )
        if knowledge_context["chunk_ids"]:
            step_model.input_data = {
                **(step_model.input_data or {}),
                "knowledge_chunk_ids": knowledge_context["chunk_ids"],
            }
        turn_prior_outputs = list(prior_outputs)
        llm_contents: list[str] = []
        final_content = ""
        final_step_output: dict[str, Any] = {}
        last_step_output: dict[str, Any] = {}
        last_action_results: list[dict[str, Any]] = []

        try:
            max_turns = self._step_turn_limit(run=run, agent=agent, step_model=step_model)
            for turn_index in range(max_turns):
                messages = self.context_builder.build(
                    agent,
                    step_schema,
                    turn_prior_outputs,
                    knowledge_snippets=knowledge_context["snippets"],
                )
                guidance = self._build_internal_turn_guidance(
                    run=run,
                    step_model=step_model,
                    turn_index=turn_index,
                    last_step_output=last_step_output,
                    last_action_results=last_action_results,
                )
                if guidance:
                    messages.append(LLMMessage(role="user", content=guidance))
                response = await self._invoke_agent_turn(
                    run_id=run_id,
                    step_model=step_model,
                    messages=messages,
                    agent=agent,
                    emitter=emitter,
                    budget_guard=budget_guard,
                    turn_index=turn_index,
                    policy_engine=policy_engine,
                )
                final_content = response.content
                llm_contents.append(response.content)

                step_output = self._extract_agent_output_payload(response.content)
                self._validate_governance_step_output(
                    agent=agent,
                    step_model=step_model,
                    step_output=step_output,
                    llm_content=response.content,
                )
                action_results = await self._execute_declared_actions(
                    run=run,
                    step_model=step_model,
                    agent=agent,
                    step_output=step_output,
                    llm_content=response.content,
                    prior_outputs=turn_prior_outputs,
                    emitter=emitter,
                )
                if action_results:
                    step_output["action_results"] = action_results

                github_pr = None
                has_pr_action = any(
                    isinstance(item, dict) and item.get("type") == "github.pr.create"
                    for item in action_results
                )
                if not has_pr_action and not action_results:
                    github_pr = await self._maybe_execute_github_pr_step(
                        run=run,
                        step_model=step_model,
                        agent=agent,
                        llm_content=response.content,
                        prior_outputs=turn_prior_outputs,
                    )
                if github_pr:
                    step_output.update(github_pr)

                final_step_output = step_output
                last_step_output = step_output
                last_action_results = action_results
                if not self._should_continue_agent_step_turn(
                    run=run,
                    step_model=step_model,
                    step_output=step_output,
                    llm_content=response.content,
                    action_results=action_results,
                ):
                    break

                turn_prior_outputs.append(
                    self._render_step_output_for_context(
                        output_data=step_output,
                        fallback_content=response.content,
                    )
                )
            else:
                diagnostic_error = self._diagnose_non_final_execution_step(
                    run=run,
                    step_model=step_model,
                    last_step_output=last_step_output,
                )
                raise ExecutionError(
                    diagnostic_error
                    or f"Agent step exceeded {max_turns} internal turns without producing final output"
                )
        except ActionApprovalRequired as exc:
            if final_step_output:
                step_model.output_data = final_step_output  # type: ignore[assignment]
            elif llm_contents:
                step_model.output_data = {"content": llm_contents[-1]}  # type: ignore[assignment]
            step_model.status = StepStatus.PAUSED
            step_model.error = None
            step_model.failure_reason = None
            step_model.output_summary = str(exc)[:500]
            run.status = RunStatus.PAUSED
            run.blocked_reason = str(exc)
            emitter.emit(
                EventType.APPROVAL_REQUESTED,
                run_id=run_id,
                step_id=step_model.id,
                payload={
                    "approval_id": exc.approval_id,
                    "action_type": exc.action_type,
                    "reason": str(exc),
                },
            )
            emitter.emit(
                EventType.RUN_STATUS_CHANGED,
                run_id=run_id,
                payload={"status": "paused", "reason": "approval_required"},
            )
            if decision_emitter:
                decision_emitter.emit(
                    DecisionType.APPROVAL_REQUIRED,
                    summary=f"Approval required for {exc.action_type}",
                    reasoning=str(exc),
                    step_id=step_model.id,
                    risk_level=RiskLevel.HIGH,
                    context={"approval_id": exc.approval_id, "action_type": exc.action_type},
                )
            raise
        except ExecutionError as exc:
            if final_step_output:
                step_model.output_data = final_step_output  # type: ignore[assignment]
            elif llm_contents:
                step_model.output_data = {"content": llm_contents[-1]}  # type: ignore[assignment]
            self._record_diagnostic_artifact(
                run_id=run_id,
                step_id=step_model.id,
                step_model=step_model,
                error=str(exc),
                llm_contents=llm_contents,
                output_data=final_step_output,
                emitter=emitter,
            )
            self._mark_step_failed(
                step_model=step_model,
                run_id=run_id,
                emitter=emitter,
                error=str(exc),
            )
            raise

        step_model.output_data = final_step_output  # type: ignore[assignment]
        step_model.output_summary = self._derive_output_summary(final_step_output, final_content)
        self._record_text_artifact(
            run_id=run_id,
            step_id=step_model.id,
            filename="output.md",
            content=final_content,
            mime_type="text/markdown",
            emitter=emitter,
        )
        self._ensure_requested_artifact(
            run=run,
            step_model=step_model,
            step_output=final_step_output,
            final_content=final_content,
        )
        quality_ok, validation_status, quality_error = self._evaluate_quality_gate(
            run=run,
            step_model=step_model,
            step_output=final_step_output,
            final_content=final_content,
        )
        step_model.validation_status = validation_status
        if not quality_ok:
            self._record_diagnostic_artifact(
                run_id=run_id,
                step_id=step_model.id,
                step_model=step_model,
                error=quality_error or "Quality gate failed",
                llm_contents=llm_contents,
                output_data=final_step_output,
                emitter=emitter,
            )
            self._mark_step_failed(
                step_model=step_model,
                run_id=run_id,
                emitter=emitter,
                error=quality_error or "Quality gate failed",
            )
            raise ExecutionError(quality_error or "Quality gate failed")

        step_model.status = StepStatus.COMPLETED
        step_model.completed_at = datetime.now(UTC)
        emitter.emit(EventType.STEP_COMPLETED, run_id=run_id, step_id=step_model.id)
        return final_content

    def _ensure_requested_artifact(
        self,
        *,
        run: RunModel,
        step_model: StepModel,
        step_output: dict[str, Any],
        final_content: str,
    ) -> None:
        if not self._step_requests_downloadable_artifact(run=run, step_model=step_model):
            return
        if self._step_output_has_created_artifact(step_output):
            return

        markdown_content = self._build_requested_artifact_markdown(
            run=run,
            step_model=step_model,
            step_output=step_output,
            final_content=final_content,
        )
        if not markdown_content:
            raise ExecutionError(
                "Пользователь запросил скачиваемый отчёт, но агент не создал артефакт и не вернул содержимое отчёта."
            )

        result = self._create_generated_artifact(
            run=run,
            step_model=step_model,
            filename=self._default_requested_artifact_filename(step_model=step_model),
            content=markdown_content,
            mime_type="text/markdown",
            metadata={"kind": "generated_report", "auto_generated": True},
            tags=["generated", "report"],
        )
        action_results = step_output.get("action_results")
        normalized_results = [item for item in action_results if isinstance(item, dict)] if isinstance(action_results, list) else []
        normalized_results.append({"type": "platform.artifact.create", "auto_generated": True, **result})
        step_output["action_results"] = normalized_results

    def _step_output_has_created_artifact(self, step_output: dict[str, Any]) -> bool:
        action_results = step_output.get("action_results")
        if not isinstance(action_results, list):
            return False
        return any(
            isinstance(item, dict) and str(item.get("type", "")).strip() == "platform.artifact.create"
            for item in action_results
        )

    def _extract_requested_artifact_content(self, *, step_output: dict[str, Any], final_content: str) -> str | None:
        for key in ("report_md", "markdown", "content"):
            value = step_output.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        extracted = self._extract_markdown_from_text((final_content or "").strip())
        if extracted:
            return extracted.strip()
        return None

    def _build_requested_artifact_markdown(
        self,
        *,
        run: RunModel,
        step_model: StepModel,
        step_output: dict[str, Any],
        final_content: str,
        fallback_markdown: str | None = None,
    ) -> str | None:
        review_payload = self._extract_structured_review_payload(
            step_output=step_output,
            final_content=final_content,
        )
        if review_payload is not None:
            return self._render_structured_review_report(
                run=run,
                step_model=step_model,
                payload=review_payload,
            )

        if isinstance(fallback_markdown, str) and fallback_markdown.strip():
            return fallback_markdown.strip()
        return self._extract_requested_artifact_content(step_output=step_output, final_content=final_content)

    def _extract_structured_review_payload(
        self,
        *,
        step_output: dict[str, Any],
        final_content: str,
    ) -> dict[str, Any] | None:
        candidates: list[dict[str, Any]] = []
        if isinstance(step_output, dict) and step_output:
            candidates.append(step_output)
        parsed = self._parse_json_object((final_content or "").strip())
        if isinstance(parsed, dict):
            candidates.append(parsed)

        for payload in candidates:
            result = payload.get("result")
            if not isinstance(result, dict):
                continue
            if any(
                key in result and result.get(key) not in (None, "", [])
                for key in (
                    "findings",
                    "inline_comments",
                    "required_fixes",
                    "strengths",
                    "non_blocking_suggestions",
                    "pr_summary",
                    "good_parts",
                    "deferred_items",
                    "risks",
                    "recommended_resolution",
                )
            ):
                return payload
        return None

    def _render_structured_review_report(
        self,
        *,
        run: RunModel,
        step_model: StepModel,
        payload: dict[str, Any],
    ) -> str:
        result = payload.get("result") if isinstance(payload.get("result"), dict) else {}
        scope = self._pick_report_value(result, "scope", "file", "target") or self._infer_review_scope(run)
        reviewer = str(payload.get("agent_role") or step_model.agent_name or "Code Review Agent").strip()
        summary = self._pick_report_value(payload, "summary") or "Проведено код-ревью. См. замечания ниже."
        pr_summary = (
            self._pick_report_value(result, "pr_summary", "overview", "scope_summary")
            or summary
        )
        verdict = self._normalize_review_verdict(self._pick_report_value(result, "verdict", "decision") or "request_changes")

        findings = [item for item in result.get("findings", []) if isinstance(item, dict)]
        inline_comments = [item for item in result.get("inline_comments", []) if isinstance(item, dict)]
        strengths = self._normalize_report_list(result.get("strengths") or result.get("good_parts"))
        required_fixes = self._normalize_report_list(result.get("required_fixes"))
        non_blocking = self._normalize_report_list(result.get("non_blocking_suggestions"))
        deferred_items = self._normalize_report_list(result.get("deferred_items"))
        context_gaps = self._normalize_report_list(result.get("context_gaps"))
        risks = self._normalize_report_list(result.get("risks"))
        recommended_resolution = self._pick_report_value(
            result,
            "recommended_resolution",
            "recommended_fix_order",
            "resolution_plan",
        )
        stack = self._pick_report_value(result, "stack", "tech_stack")

        severity_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for finding in findings:
            severity_groups[self._normalize_review_severity(finding.get("severity"))].append(finding)

        finding_counts: list[str] = []
        for severity in ("blocker", "major", "minor", "info"):
            count = len(severity_groups.get(severity, []))
            if count:
                finding_counts.append(f"{count} {self._severity_count_label(severity, count)}")

        metrics = self._normalize_report_metrics(result.get("metrics"))
        verdict_heading = self._format_review_verdict(verdict)
        recommendation_heading = self._format_review_recommendation_heading(verdict)

        lines = [
            f"# Code Review - `{scope}`",
            "",
            f"> **Объект:** {scope}",
        ]
        if stack:
            lines.append(f"> **Стек:** {stack}")
        lines.extend(
            [
            f"> **Дата ревью:** {datetime.now(UTC).strftime('%d.%m.%Y')}",
            f"> **Ревьюер:** {reviewer}",
            "",
            "---",
            "",
            "## 1. Итоговый вердикт",
            "",
            f"### {verdict_heading}",
            "",
            summary,
            ]
        )

        if finding_counts or metrics:
            key_figures = list(finding_counts)
            key_figures.extend(metrics)
            lines.extend(["", "Ключевые цифры: " + ", ".join(key_figures) + "."])

        lines.extend(["", "---", "", "## 2. Краткое резюме PR", "", pr_summary])

        if strengths:
            lines.extend(["", "---", "", "## 3. Что хорошо", ""])
            lines.extend(f"- {item}" for item in strengths)

        lines.extend(["", "---", "", "## 4. Основные замечания", ""])
        if findings:
            for severity in ("blocker", "major", "minor"):
                items = severity_groups.get(severity, [])
                if not items:
                    continue
                lines.extend([f"### {self._format_review_severity_heading(severity)}", ""])
                for finding in items:
                    lines.extend(self._render_review_finding_block(finding))
        else:
            lines.append("Существенных замечаний не выявлено.")

        suggestions = [*severity_groups.get("info", []), *self._normalize_report_objects(result.get("suggestions"))]
        if non_blocking or suggestions:
            lines.extend(["", "### 💡 SUGGESTIONS", ""])
            for suggestion in suggestions:
                if isinstance(suggestion, dict):
                    lines.extend(self._render_suggestion_block(suggestion))
                else:
                    lines.append(f"- {suggestion}")
            for item in non_blocking:
                lines.append(f"- {item}")

        if inline_comments:
            lines.extend(["", "---", "", "## 5. Inline-комментарии", ""])
            for comment in inline_comments:
                lines.extend(self._render_inline_comment_block(comment=comment, default_scope=scope))

        postponed = deferred_items or non_blocking
        if postponed:
            lines.extend(["", "---", "", "## 6. Что можно отложить (не блокирует merge)", ""])
            lines.extend(f"- {item}" for item in postponed)

        risk_items = [*risks, *context_gaps]
        if risk_items:
            lines.extend(["", "---", "", "## 7. Риски и пробелы контекста", ""])
            lines.extend(f"- {item}" for item in risk_items)

        lines.extend(
            [
                "",
                "---",
                "",
                "## 8. Рекомендованное решение",
                "",
                f"### {recommendation_heading}",
                "",
            ]
        )
        if required_fixes:
            lines.extend(["Обязательные действия перед merge:", ""])
            lines.extend(f"- {item}" for item in required_fixes)
            lines.append("")
        if recommended_resolution:
            lines.append(recommended_resolution)
            lines.append("")
        lines.append(self._review_final_recommendation(verdict=verdict, required_fixes=required_fixes))
        return "\n".join(lines).strip() + "\n"

    def _render_review_finding_block(self, finding: dict[str, Any]) -> list[str]:
        finding_id = self._pick_report_value(finding, "id") or "Finding"
        severity = self._normalize_review_severity(finding.get("severity"))
        mandatory = self._pick_report_value(finding, "mandatory", "required") or "must_fix"
        category = self._pick_report_value(finding, "category") or "general"
        location = self._pick_report_value(finding, "where", "location", "path") or "n/a"
        problem = self._pick_report_value(finding, "problem", "title") or "Не указано."
        impact = self._pick_report_value(finding, "why_it_matters", "impact", "risk") or "Не указано."
        proposal = self._pick_report_value(finding, "proposal", "recommendation", "fix") or "Не указано."
        critical = self._format_report_bool(finding.get("critical"))
        important = self._format_report_bool(finding.get("important"))
        blocks_merge = self._format_report_bool(finding.get("blocks_merge"))
        merge_blocker_reason = self._pick_report_value(finding, "merge_blocker_reason")
        confidence = self._pick_report_value(finding, "confidence")
        code_quote = self._pick_report_value(finding, "code_quote", "snippet", "example")
        example_fix = self._pick_report_value(finding, "example_fix")

        lines = [
            f"#### {finding_id}",
            "",
            "| Поле | Значение |",
            "|------|----------|",
            f"| **Severity** | {self._format_review_severity(severity)} |",
            f"| **Обязательность** | {mandatory} |",
            f"| **Критично** | {critical} |",
            f"| **Важно** | {important} |",
            f"| **Категория** | {category} |",
            f"| **Где** | `{location}` |",
            f"| **Блокирует merge** | {blocks_merge} |",
            "",
            "**Проблема:**",
            problem,
            "",
            "**Почему это важно:**",
            impact,
            "",
            "**Что предлагается:**",
            proposal,
            "",
        ]
        if merge_blocker_reason:
            lines.extend(["**Почему блокирует merge:**", merge_blocker_reason, ""])
        if code_quote:
            lines.extend(["**Фрагмент кода:**", "```ts", code_quote, "```", ""])
        if example_fix:
            lines.extend(["**Пример исправления:**", "```ts", example_fix, "```", ""])
        if confidence:
            lines.extend([f"**Confidence:** {confidence}", ""])
        return lines

    def _pick_report_value(self, payload: dict[str, Any], *keys: str) -> str:
        for key in keys:
            value = payload.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                return str(value)
        return ""

    def _normalize_report_list(self, value: Any) -> list[str]:
        if not isinstance(value, list):
            return []
        normalized: list[str] = []
        for item in value:
            text = self._stringify_report_item(item)
            if text:
                normalized.append(text)
        return normalized

    def _normalize_report_objects(self, value: Any) -> list[dict[str, Any]]:
        if not isinstance(value, list):
            return []
        return [item for item in value if isinstance(item, dict)]

    def _normalize_review_severity(self, value: Any) -> str:
        raw = str(value or "").strip().lower()
        if raw in {"blocker", "critical"}:
            return "blocker"
        if raw in {"major", "high"}:
            return "major"
        if raw in {"minor", "medium", "low"}:
            return "minor"
        return "info"

    def _severity_count_label(self, severity: str, count: int) -> str:
        labels = {
            "blocker": ("blocker", "blockers"),
            "major": ("major", "major"),
            "minor": ("minor", "minor"),
            "info": ("info", "info"),
        }
        singular, plural = labels.get(severity, ("issue", "issues"))
        return singular if count == 1 else plural

    def _format_review_severity(self, severity: str) -> str:
        labels = {
            "blocker": "Blocker",
            "major": "Major",
            "minor": "Minor",
            "info": "Info",
        }
        return labels.get(severity, severity.title())

    def _format_review_severity_heading(self, severity: str) -> str:
        labels = {
            "blocker": "🔴 BLOCKERS",
            "major": "🟠 MAJOR",
            "minor": "🟡 MINOR",
            "info": "💡 SUGGESTIONS",
        }
        return labels.get(severity, self._format_review_severity(severity))

    def _normalize_review_verdict(self, value: str) -> str:
        verdict = str(value or "").strip().lower()
        if verdict in {"approve", "approved", "pass"}:
            return "approve"
        if verdict in {"blocked", "need_more_context"}:
            return "blocked"
        return "request_changes"

    def _format_review_verdict(self, verdict: str) -> str:
        labels = {
            "approve": "🟢 Approve",
            "blocked": "🟡 Blocked",
            "request_changes": "🔴 Request Changes",
        }
        return labels.get(verdict, verdict.replace("_", " ").title())

    def _format_review_recommendation_heading(self, verdict: str) -> str:
        labels = {
            "approve": "🟢 Рекомендация: Approve",
            "blocked": "🟡 Рекомендация: Blocked",
            "request_changes": "🔴 Рекомендация: Request Changes",
        }
        return labels.get(verdict, "🔴 Рекомендация: Request Changes")

    def _normalize_report_metrics(self, value: Any) -> list[str]:
        if not isinstance(value, dict):
            return []
        metrics: list[str] = []
        for key, raw in value.items():
            if isinstance(raw, bool):
                continue
            if isinstance(raw, (int, float)):
                metrics.append(f"{self._humanize_metric_name(str(key))}: {raw}")
            elif isinstance(raw, str) and raw.strip():
                metrics.append(f"{self._humanize_metric_name(str(key))}: {raw.strip()}")
        return metrics

    def _humanize_metric_name(self, name: str) -> str:
        normalized = str(name or "").strip().replace("_", " ")
        return normalized[:1].upper() + normalized[1:] if normalized else "Metric"

    def _stringify_report_item(self, item: Any) -> str:
        if isinstance(item, str):
            return item.strip()
        if isinstance(item, dict):
            category = self._pick_report_value(item, "category", "type", "area")
            title = self._pick_report_value(item, "title", "name", "label")
            body = self._pick_report_value(
                item,
                "suggestion",
                "recommendation",
                "description",
                "summary",
                "detail",
                "text",
                "comment",
                "risk",
                "problem",
                "value",
            )
            if category and body:
                return f"**{category}**: {body}"
            if title and body and title.lower() != body.lower():
                return f"**{title}**: {body}"
            return body or title
        if isinstance(item, (int, float)) and not isinstance(item, bool):
            return str(item)
        return ""

    def _render_inline_comment_block(self, *, comment: dict[str, Any], default_scope: str) -> list[str]:
        path = self._pick_report_value(comment, "path", "file") or default_scope
        line = self._pick_report_value(comment, "line", "where") or "n/a"
        title = self._pick_report_value(comment, "title") or "Комментарий"
        body = self._pick_report_value(comment, "comment", "body", "problem") or "Не указано."
        suggestion = self._pick_report_value(comment, "suggestion", "proposal", "recommendation")
        lines = [
            f"### `{path}:{line}` - {title}",
            "",
            body,
            "",
        ]
        if suggestion:
            lines.extend(["Что предлагается:", suggestion, ""])
        return lines

    def _render_suggestion_block(self, suggestion: dict[str, Any]) -> list[str]:
        suggestion_id = self._pick_report_value(suggestion, "id")
        title = self._pick_report_value(suggestion, "title", "name") or "Suggestion"
        category = self._pick_report_value(suggestion, "category")
        body = self._pick_report_value(
            suggestion,
            "suggestion",
            "recommendation",
            "description",
            "summary",
            "detail",
            "comment",
        )
        heading = f"#### {suggestion_id} — {title}" if suggestion_id else f"#### {title}"
        lines = [heading, ""]
        if category:
            lines.extend([f"- Категория: {category}", ""])
        if body:
            lines.extend([body, ""])
        return lines

    def _review_final_recommendation(self, *, verdict: str, required_fixes: list[str]) -> str:
        if verdict == "approve":
            return "Изменения можно принимать. Критичных замечаний не осталось."
        if verdict == "blocked":
            return "Для завершения ревью недостаточно контекста. Сначала нужно закрыть пробелы в данных и затем повторить проверку."
        if required_fixes:
            return "Перед merge необходимо закрыть обязательные замечания из раздела выше и затем повторно запустить ревью."
        return "Изменения пока не готовы к merge. Требуется доработка и повторная проверка."

    def _format_report_bool(self, value: Any) -> str:
        if isinstance(value, bool):
            return "да" if value else "нет"
        return "нет"

    def _infer_review_scope(self, run: RunModel) -> str:
        if isinstance(run.config, dict):
            input_files = run.config.get("input_files")
            if isinstance(input_files, list) and input_files:
                first = input_files[0]
                if isinstance(first, dict):
                    path = first.get("relative_path") or first.get("name")
                    if isinstance(path, str) and path.strip():
                        return path.strip()
        return "review-target"

    def _default_requested_artifact_filename(self, *, step_model: StepModel) -> str:
        base = str(step_model.title or step_model.agent_name or "report").strip().lower()
        normalized = re.sub(r"[^a-z0-9]+", "-", base).strip("-")
        return f"{normalized or 'report'}.md"

    def _normalize_artifact_filename(self, raw_filename: str) -> str:
        filename = Path(str(raw_filename or "").strip()).name.strip()
        if not filename:
            raise ExecutionError("Artifact filename is required")
        if filename in {".", ".."} or len(filename) > 120:
            raise ExecutionError("Artifact filename is invalid")
        return filename

    def _create_generated_artifact(
        self,
        *,
        run: RunModel,
        step_model: StepModel,
        filename: str,
        content: str,
        mime_type: str,
        metadata: dict[str, Any] | None = None,
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        path, persisted = self._persist_named_artifact_file(
            run_id=run.id,
            step_id=step_model.id,
            filename=filename,
            content=content,
        )
        artifact_id = _uuid()
        self.session.add(
            ArtifactModel(
                id=artifact_id,
                step_id=step_model.id,
                run_id=run.id,
                path=path,
                mime_type=mime_type,
                size_bytes=len(content.encode("utf-8")),
                metadata_json={"persisted_to_disk": persisted, **(metadata or {})},
                tags=tags or [],
            )
        )
        return {
            "success": True,
            "artifact_id": artifact_id,
            "path": path,
            "mime_type": mime_type,
            "size_bytes": len(content.encode("utf-8")),
            "persisted_to_disk": persisted,
        }

    async def _execute_declared_actions(
        self,
        *,
        run: RunModel,
        step_model: StepModel,
        agent: AgentSchema,
        step_output: dict[str, Any],
        llm_content: str,
        prior_outputs: list[str],
        emitter: EventEmitter,
    ) -> list[dict[str, Any]]:
        actions = self._extract_declared_actions(step_output, llm_content)
        if not actions:
            return []

        results: list[dict[str, Any]] = []
        cached_results = self._action_result_map(step_output, prior_outputs)
        for index, action in enumerate(actions):
            normalized_action = self._rewrite_declared_action_for_runtime(
                run=run,
                step_model=step_model,
                action=action,
                llm_content=llm_content,
                prior_outputs=prior_outputs,
            )
            action_type = self._normalize_action_type(normalized_action)
            if not action_type:
                raise ExecutionError(f"Action #{index + 1} has no valid 'type'")
            self._ensure_action_permission(agent, action_type)
            await self._enforce_action_runtime_permissions(
                run=run,
                step_model=step_model,
                agent=agent,
                action=normalized_action,
                action_type=action_type,
            )
            emitter.emit(
                EventType.ACTION_STARTED,
                run_id=run.id,
                step_id=step_model.id,
                payload={
                    "action_type": action_type,
                    "action": self._redact_action_payload(normalized_action),
                },
            )
            signature = self._action_signature(action_type, normalized_action)
            if signature in cached_results:
                cached_result = dict(cached_results[signature])
                emitter.emit(
                    EventType.ACTION_COMPLETED,
                    run_id=run.id,
                    step_id=step_model.id,
                    payload={
                        "action_type": action_type,
                        "action": self._redact_action_payload(normalized_action),
                        "result": self._summarize_action_result(cached_result),
                        "cached": True,
                    },
                )
                results.append({"type": action_type, **cached_result})
                continue
            try:
                result = await self._execute_single_action(
                    run=run,
                    step_model=step_model,
                    action=normalized_action,
                    action_type=action_type,
                    llm_content=llm_content,
                    prior_outputs=prior_outputs,
                )
            except ExecutionError as exc:
                emitter.emit(
                    EventType.ACTION_FAILED,
                    run_id=run.id,
                    step_id=step_model.id,
                    payload={
                        "action_type": action_type,
                        "action": self._redact_action_payload(normalized_action),
                        "error": str(exc),
                    },
                )
                raise
            emitter.emit(
                EventType.ACTION_COMPLETED,
                run_id=run.id,
                step_id=step_model.id,
                payload={
                    "action_type": action_type,
                    "action": self._redact_action_payload(normalized_action),
                    "result": self._summarize_action_result(result),
                },
            )
            results.append({"type": action_type, **result})
        return results

    def _extract_declared_actions(self, step_output: dict[str, Any], llm_content: str) -> list[dict[str, Any]]:
        raw_actions = step_output.get("actions")
        if isinstance(raw_actions, list):
            normalized = [item for item in raw_actions if isinstance(item, dict)]
            if normalized:
                return normalized

        json_actions = self._extract_actions_from_json_candidates(llm_content)
        if json_actions:
            return json_actions
        legacy_actions = self._extract_legacy_tool_calls(llm_content)
        if legacy_actions:
            return legacy_actions
        return []

    def _extract_actions_from_json_candidates(self, text: str) -> list[dict[str, Any]]:
        candidates: list[str] = []
        stripped = (text or "").strip()
        if stripped:
            candidates.append(stripped)

        fenced_blocks = re.findall(r"```(?:json)?\s*([\s\S]*?)```", text or "", flags=re.IGNORECASE)
        candidates.extend(block.strip() for block in fenced_blocks if block.strip())
        embedded_objects = re.findall(
            r"(\{[\s\S]*?\"actions\"\s*:\s*\[[\s\S]*?\][\s\S]*?\})",
            text or "",
            flags=re.IGNORECASE,
        )
        candidates.extend(block.strip() for block in embedded_objects if block.strip())

        for candidate in candidates:
            try:
                parsed = json.loads(candidate)
            except Exception:
                continue
            if isinstance(parsed, dict) and isinstance(parsed.get("actions"), list):
                normalized = [item for item in parsed["actions"] if isinstance(item, dict)]
                if normalized:
                    return normalized
        return []

    def _extract_legacy_tool_calls(self, llm_content: str) -> list[dict[str, Any]]:
        text = (llm_content or "").strip()
        if "<tool_call>" not in text:
            return []

        actions: list[dict[str, Any]] = []
        blocks = re.findall(
            r"<tool_call>\s*<function=(?P<function>[^>]+)>\s*(?P<body>[\s\S]*?)</function>\s*</tool_call>",
            text,
            flags=re.IGNORECASE,
        )
        for function_name, body in blocks:
            params = {
                name.strip(): value.strip()
                for name, value in re.findall(
                    r"<parameter=(?P<name>[^>]+)>\s*(?P<value>[\s\S]*?)</parameter>",
                    body,
                    flags=re.IGNORECASE,
                )
            }
            actions.append({"type": function_name.strip(), **params})
        return actions

    def _rewrite_declared_action_for_runtime(
        self,
        *,
        run: RunModel,
        step_model: StepModel,
        action: dict[str, Any],
        llm_content: str,
        prior_outputs: list[str],
    ) -> dict[str, Any]:
        normalized = dict(action)
        action_type = self._normalize_action_type(normalized)
        if action_type not in {"system.file.read", "github.repo.read"}:
            return normalized

        raw_path = str(normalized.get("path", "")).strip()
        if not raw_path:
            repository = str(normalized.get("repository", "")).strip()
            if self._is_pull_request_review_step(step_model.instruction, run.user_task) and repository:
                pr_ref = self._extract_github_pr_ref(run.user_task, step_model.instruction)
                if pr_ref:
                    owner, repo, pr_number = pr_ref
                    if repository in {f"{owner}/{repo}", repo}:
                        return {
                            "type": "github.pr.read",
                            "repository": f"{owner}/{repo}",
                            "pr_number": pr_number,
                        }
            return normalized

        repo_ref = self._extract_github_repo_ref(
            run.user_task,
            step_model.instruction,
            llm_content,
            *prior_outputs,
        )
        if not repo_ref:
            return normalized
        owner, repo = repo_ref

        if raw_path in {repo, f"{owner}/{repo}", f"https://github.com/{owner}/{repo}"}:
            pr_ref = self._extract_github_pr_ref(run.user_task, step_model.instruction)
            if pr_ref and pr_ref[0] == owner and pr_ref[1] == repo:
                return {
                    "type": "github.pr.read",
                    "repository": f"{owner}/{repo}",
                    "pr_number": pr_ref[2],
                }
            return {
                "type": "github.repo.read",
                "repository": f"{owner}/{repo}",
            }
        return normalized

    def _redact_action_payload(self, action: dict[str, Any]) -> dict[str, Any]:
        redacted = dict(action)
        if "content" in redacted and isinstance(redacted["content"], str):
            redacted["content_preview"] = redacted["content"][:200]
            redacted["content"] = f"<redacted:{len(redacted['content'])} chars>"
        if "readme_content" in redacted and isinstance(redacted["readme_content"], str):
            redacted["readme_content_preview"] = redacted["readme_content"][:200]
            redacted["readme_content"] = f"<redacted:{len(redacted['readme_content'])} chars>"
        return redacted

    def _summarize_action_result(self, result: dict[str, Any]) -> dict[str, Any]:
        summary: dict[str, Any] = {}
        for key, value in result.items():
            if key in {"readme_preview"} and isinstance(value, str):
                summary[key] = value[:300]
                continue
            if isinstance(value, str) and len(value) > 500:
                summary[key] = f"{value[:500]}...[truncated]"
                continue
            summary[key] = value
        return summary

    def _action_signature(self, action_type: str, action: dict[str, Any]) -> str:
        normalized = {key: value for key, value in action.items() if key not in {"summary"}}
        try:
            payload = json.dumps(normalized, ensure_ascii=True, sort_keys=True)
        except Exception:
            payload = str(normalized)
        return f"{action_type}:{payload}"

    def _action_result_map(
        self,
        step_output: dict[str, Any],
        prior_outputs: list[str],
    ) -> dict[str, dict[str, Any]]:
        result_map: dict[str, dict[str, Any]] = {}
        sources: list[dict[str, Any]] = [step_output]
        for text in prior_outputs:
            parsed = self._parse_json_object(text)
            if isinstance(parsed, dict):
                sources.append(parsed)

        for payload in sources:
            raw_results = payload.get("action_results")
            if not isinstance(raw_results, list):
                continue
            for item in raw_results:
                if not isinstance(item, dict):
                    continue
                action_type = self._normalize_action_type(item)
                if not action_type:
                    continue
                signature_source = {"type": action_type}
                if "repository" in item:
                    signature_source["repository"] = item["repository"]
                if "path" in item:
                    signature_source["path"] = item["path"]
                if "url" in item:
                    signature_source["url"] = item["url"]
                result_map[self._action_signature(action_type, signature_source)] = {
                    key: value for key, value in item.items() if key != "type"
                }
        return result_map

    def _normalize_action_type(self, action: dict[str, Any]) -> str:
        raw_type = action.get("type") or action.get("action")
        if not isinstance(raw_type, str):
            return ""
        normalized = raw_type.strip().lower().replace("_", ".")
        aliases = {
            "system.file.read": "system.file.read",
            "system.file.write": "system.file.write",
            "system.file.readall": "system.file.read",
            "system.file.writeall": "system.file.write",
            "github.repo.read": "github.repo.read",
            "github.branch.create": "github.branch.create",
            "github.files.commit": "github.files.commit",
            "github.checks.read": "github.checks.read",
            "github.pr.read": "github.pr.read",
            "github.pr.create": "github.pr.create",
            "github.pr.merge": "github.pr.merge",
            "github.pr.comment": "github.pr.comment",
            "github.repo.create": "github.repo.create",
            "github.workflow.run": "github.workflow.run",
            "platform.runs.view": "platform.runs.view",
            "platform.logs.view": "platform.logs.view",
            "platform.artifacts.view": "platform.artifacts.view",
            "platform.artifact.create": "platform.artifact.create",
            "platform.approvals.handle": "platform.approvals.handle",
            "system.shell.run": "system.shell.run",
            "system.network.fetch": "system.network.fetch",
        }
        return aliases.get(normalized, normalized)

    def _ensure_action_permission(self, agent: AgentSchema, action_type: str) -> None:
        if action_type == "platform.artifact.create":
            return
        grants = set(agent.tool_grants or [])
        required_any = {
            "system.file.read": [{"system.file_read", "system.read"}],
            "system.file.write": [{"system.file_write", "system.edit"}],
            "system.shell.run": [{"system.shell"}],
            "system.network.fetch": [{"system.network"}],
            "github.repo.read": [{"github.repo.read"}],
            "github.branch.create": [{"github.pr.create"}],
            "github.files.commit": [{"github.pr.create"}],
            "github.checks.read": [{"github.repo.read"}],
            "github.pr.read": [{"github.repo.read"}],
            "github.pr.create": [{"github.pr.create"}],
            "github.pr.merge": [{"github.pr.merge", "github.pr.create"}],
            "github.pr.comment": [{"github.pr.comment"}],
            "github.repo.create": [{"github.repo.create"}],
            "github.workflow.run": [{"github.workflow.run"}],
            "platform.runs.view": [{"platform.runs.view"}],
            "platform.logs.view": [{"platform.logs.view"}],
            "platform.artifacts.view": [{"platform.artifacts.view"}],
            "platform.approvals.handle": [{"platform.approvals.handle"}],
        }.get(action_type)
        if required_any is None:
            raise ExecutionError(f"Unsupported action type '{action_type}'")
        for options in required_any:
            if options & grants:
                return
        required = " or ".join(sorted(next(iter(required_any), set())))
        raise ExecutionError(
            f"Agent '{agent.name}' has no permission for action '{action_type}'. Required: {required}"
        )

    async def _enforce_action_runtime_permissions(
        self,
        *,
        run: RunModel,
        step_model: StepModel,
        agent: AgentSchema,
        action: dict[str, Any],
        action_type: str,
    ) -> None:
        try:
            await self._policy_gate.enforce(
                run=run,
                step_model=step_model,
                agent=agent,
                action=action,
                action_type=action_type,
            )
        except RuntimeError as exc:
            raise ExecutionError(str(exc)) from exc

    async def _get_permission_enforcer(
        self,
        *,
        run: RunModel,
        agent: AgentSchema,
    ) -> Any:
        return await self._policy_gate.get_permission_enforcer(run=run, agent=agent)

    async def _ensure_action_approval(
        self,
        *,
        run: RunModel,
        step_model: StepModel,
        agent: AgentSchema,
        approval_type: str,
        approval_payload: dict[str, Any],
    ) -> None:
        try:
            await self._policy_gate.ensure_action_approval(
                run=run,
                step_model=step_model,
                agent=agent,
                approval_type=approval_type,
                approval_payload=approval_payload,
            )
        except RuntimeError as exc:
            raise ExecutionError(str(exc)) from exc

    async def _get_latest_matching_action_approval(
        self,
        *,
        step_id: str,
        approval_type: str,
        approval_key: str,
    ) -> ApprovalModel | None:
        return await self._policy_gate.get_latest_matching_action_approval(
            step_id=step_id,
            approval_type=approval_type,
            approval_key=approval_key,
        )

    def _build_action_approval_key(self, *, action_type: str, action: dict[str, Any]) -> str:
        return self._policy_gate.build_action_approval_key(action_type=action_type, action=action)

    def _extract_action_domain(self, *, action: dict[str, Any]) -> str:
        return self._policy_gate.extract_action_domain(action=action)

    async def _execute_single_action(
        self,
        *,
        run: RunModel,
        step_model: StepModel,
        action: dict[str, Any],
        action_type: str,
        llm_content: str,
        prior_outputs: list[str],
    ) -> dict[str, Any]:
        if action_type == "github.repo.read":
            return await self._action_github_repo_read(run=run, action=action)
        if action_type == "github.branch.create":
            return await self._action_github_branch_create(run=run, action=action)
        if action_type == "github.files.commit":
            return await self._action_github_files_commit(run=run, action=action)
        if action_type == "github.checks.read":
            return await self._action_github_checks_read(run=run, action=action)
        if action_type == "github.pr.read":
            return await self._action_github_pr_read(run=run, action=action)
        if action_type == "github.repo.create":
            return await self._action_github_repo_create(action=action)
        if action_type == "github.pr.merge":
            return await self._action_github_pr_merge(run=run, action=action)
        if action_type == "github.pr.comment":
            return await self._action_github_pr_comment(run=run, action=action)
        if action_type == "github.workflow.run":
            return await self._action_github_workflow_run(run=run, action=action)
        if action_type == "github.pr.create":
            return await self._action_github_pr_create(
                run=run,
                step_model=step_model,
                action=action,
                llm_content=llm_content,
                prior_outputs=prior_outputs,
            )
        if action_type == "system.file.read":
            return await self._action_system_file_read(run=run, action=action)
        if action_type == "system.file.write":
            return await self._action_system_file_write(run=run, action=action)
        if action_type == "system.shell.run":
            return await self._action_system_shell_run(run=run, action=action)
        if action_type == "system.network.fetch":
            return await self._action_system_network_fetch(action=action)
        if action_type == "platform.runs.view":
            return await self._action_platform_runs_view(run=run, action=action)
        if action_type == "platform.logs.view":
            return await self._action_platform_logs_view(run=run, action=action)
        if action_type == "platform.artifacts.view":
            return await self._action_platform_artifacts_view(run=run, action=action)
        if action_type == "platform.artifact.create":
            return await self._action_platform_artifact_create(
                run=run,
                step_model=step_model,
                action=action,
                llm_content=llm_content,
            )
        if action_type == "platform.approvals.handle":
            return await self._action_platform_approvals_handle(action=action)

        raise ExecutionError(f"Unsupported action type '{action_type}'")

    async def _maybe_execute_github_pr_step(
        self,
        *,
        run: RunModel,
        step_model: StepModel,
        agent: AgentSchema,
        llm_content: str,
        prior_outputs: list[str],
    ) -> dict[str, Any] | None:
        if not self._is_pull_request_step(step_model.instruction):
            return None

        if not self._has_tool_grant(agent, "github.pr.create"):
            raise ExecutionError(
                f"Agent '{agent.name}' has no permission 'github.pr.create' required for PR creation"
            )
        if not self._has_tool_grant(agent, "github.repo.read"):
            raise ExecutionError(
                f"Agent '{agent.name}' has no permission 'github.repo.read' required for repository access"
            )

        connection = await self._get_latest_github_connection()
        if not connection:
            raise ExecutionError("No connected GitHub account found. Connect GitHub in Settings first.")
        if not self._has_repo_scope(connection.scope):
            raise ExecutionError(
                "Connected GitHub account token has insufficient scope. Reconnect with 'repo' scope."
            )

        repo_ref = self._extract_github_repo_ref(run.user_task, step_model.instruction, llm_content, *prior_outputs)
        if not repo_ref:
            raise ExecutionError("Cannot detect GitHub repository URL in task/instruction.")
        owner, repo = repo_ref

        readme_content = self._extract_readme_content(llm_content, prior_outputs)
        if not readme_content:
            raise ExecutionError(
                "Cannot create README.md content for Pull Request. Return markdown README in agent output."
            )

        pr_title = self._build_pr_title(run.user_task)
        pr_body = self._build_pr_body(llm_content)
        branch_name = self._build_pr_branch_name(run.id, step_model.order)

        return await self._create_github_pr(
            connection=connection,
            owner=owner,
            repo=repo,
            branch_name=branch_name,
            readme_content=readme_content,
            pr_title=pr_title,
            pr_body=pr_body,
        )

    async def _action_github_repo_read(
        self,
        *,
        run: RunModel,
        action: dict[str, Any],
    ) -> dict[str, Any]:
        if self._run_uses_local_project(run) and self._action_references_current_project(action):
            return await self._action_local_project_read(run=run)

        try:
            owner, repo = self._resolve_github_target(
                run=run,
                action=action,
            )
        except ExecutionError:
            if self._run_uses_local_project(run):
                return await self._action_local_project_read(run=run)
            raise

        connection = await self._get_github_connection_or_raise()
        headers = self._github_headers(connection)
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.get(
                f"https://api.github.com/repos/{owner}/{repo}",
                headers=headers,
            )
            payload = self._ensure_github_success(response)
            default_branch = str(payload.get("default_branch", "") or "main")

            root_response = await client.get(
                f"https://api.github.com/repos/{owner}/{repo}/contents",
                headers=headers,
                params={"ref": default_branch},
            )
            root_payload = self._ensure_github_success(root_response)

            readme_response = await client.get(
                f"https://api.github.com/repos/{owner}/{repo}/readme",
                headers=headers,
                params={"ref": default_branch},
            )

        root_entries: list[dict[str, Any]] = []
        if isinstance(root_payload, list):
            for item in root_payload[:200]:
                if not isinstance(item, dict):
                    continue
                root_entries.append(
                    {
                        "name": item.get("name", ""),
                        "path": item.get("path", ""),
                        "type": item.get("type", ""),
                        "size": item.get("size", 0),
                    }
                )

        readme_exists = False
        readme_path = ""
        readme_preview = ""
        if readme_response.status_code == 200:
            readme_exists = True
            readme_payload = self._ensure_github_success(readme_response)
            readme_path = str(readme_payload.get("path", "") or "")
            encoded = readme_payload.get("content")
            if isinstance(encoded, str) and encoded.strip():
                compact = encoded.replace("\n", "")
                try:
                    decoded = base64.b64decode(compact, validate=False).decode("utf-8", errors="replace")
                    readme_preview = decoded[:4000]
                except Exception:
                    readme_preview = ""
        elif readme_response.status_code != 404:
            self._ensure_github_success(readme_response)

        return {
            "success": True,
            "repository": f"{owner}/{repo}",
            "default_branch": default_branch,
            "private": bool(payload.get("private", False)),
            "html_url": payload.get("html_url", ""),
            "root_entries": root_entries,
            "readme_exists": readme_exists,
            "readme_path": readme_path,
            "readme_preview": readme_preview,
        }

    async def _action_github_branch_create(
        self,
        *,
        run: RunModel,
        action: dict[str, Any],
    ) -> dict[str, Any]:
        connection = await self._get_github_connection_or_raise()
        owner, repo = self._resolve_github_target(run=run, action=action)
        branch_name = str(action.get("branch") or action.get("branch_name") or "").strip()
        if not branch_name:
            raise ExecutionError("Action 'github.branch.create' requires field 'branch'")

        base_branch = str(action.get("base_branch") or action.get("base") or "").strip() or None
        headers = self._github_headers(connection)
        async with httpx.AsyncClient(timeout=30.0) as client:
            created, resolved_base_branch = await self._ensure_github_branch(
                client=client,
                headers=headers,
                owner=owner,
                repo=repo,
                branch_name=branch_name,
                base_branch=base_branch,
            )
        return {
            "success": True,
            "repository": f"{owner}/{repo}",
            "branch_name": branch_name,
            "base_branch": resolved_base_branch,
            "branch_created": created,
        }

    async def _action_local_project_read(self, *, run: RunModel) -> dict[str, Any]:
        workspace_root = await self._get_workspace_root_for_run(run)
        project_root = self._get_project_base_dir(run=run, workspace_root=workspace_root)
        working_directory = str(project_root.relative_to(workspace_root))
        root_entries = [
            {
                "name": entry.name,
                "type": "dir" if entry.is_dir() else "file",
            }
            for entry in sorted(project_root.iterdir(), key=lambda item: (item.is_file(), item.name.lower()))[:200]
        ]

        readme_path = ""
        readme_preview = ""
        readme_exists = False
        for candidate_name in ("README.md", "README.MD", "Readme.md", "readme.md"):
            candidate = project_root / candidate_name
            if not candidate.exists() or not candidate.is_file():
                continue
            readme_exists = True
            readme_path = str(candidate.relative_to(workspace_root))
            try:
                readme_preview = candidate.read_text(encoding="utf-8")[:4000]
            except Exception:
                readme_preview = ""
            break

        return {
            "success": True,
            "source_type": "local_path",
            "working_directory": working_directory,
            "root_entries": root_entries,
            "readme_exists": readme_exists,
            "readme_path": readme_path,
            "readme_preview": readme_preview,
        }

    async def _action_github_pr_read(
        self,
        *,
        run: RunModel,
        action: dict[str, Any],
    ) -> dict[str, Any]:
        connection = await self._get_github_connection_or_raise()
        owner, repo = self._resolve_github_target(
            run=run,
            action=action,
        )

        pr_number_raw = action.get("pr_number")
        if pr_number_raw is None:
            pr_number_raw = action.get("number")
        if pr_number_raw is None:
            pr_ref = self._extract_github_pr_ref(
                run.user_task,
                str(action.get("repository", "") or ""),
            )
            if pr_ref and pr_ref[0] == owner and pr_ref[1] == repo:
                pr_number_raw = pr_ref[2]
        try:
            pr_number = int(pr_number_raw)
        except (TypeError, ValueError):
            raise ExecutionError("Action 'github.pr.read' requires numeric field 'pr_number'") from None

        headers = self._github_headers(connection)
        async with httpx.AsyncClient(timeout=20.0) as client:
            pr_response = await client.get(
                f"https://api.github.com/repos/{owner}/{repo}/pulls/{pr_number}",
                headers=headers,
            )
            pr_payload = self._ensure_github_success(pr_response)

            files_response = await client.get(
                f"https://api.github.com/repos/{owner}/{repo}/pulls/{pr_number}/files",
                headers=headers,
                params={"per_page": "100"},
            )
            files_payload = self._ensure_github_success(files_response)

            comments_response = await client.get(
                f"https://api.github.com/repos/{owner}/{repo}/issues/{pr_number}/comments",
                headers=headers,
                params={"per_page": "30"},
            )
            comments_payload = self._ensure_github_success(comments_response)

        changed_files: list[dict[str, Any]] = []
        if isinstance(files_payload, list):
            for item in files_payload[:100]:
                if not isinstance(item, dict):
                    continue
                changed_files.append(
                    {
                        "filename": item.get("filename", ""),
                        "status": item.get("status", ""),
                        "additions": item.get("additions", 0),
                        "deletions": item.get("deletions", 0),
                        "changes": item.get("changes", 0),
                        "patch": str(item.get("patch", "") or "")[:4000],
                    }
                )

        issue_comments: list[dict[str, Any]] = []
        if isinstance(comments_payload, list):
            for item in comments_payload[:30]:
                if not isinstance(item, dict):
                    continue
                user = item.get("user") if isinstance(item.get("user"), dict) else {}
                issue_comments.append(
                    {
                        "user": user.get("login", "") if isinstance(user, dict) else "",
                        "body": str(item.get("body", "") or "")[:4000],
                        "created_at": item.get("created_at"),
                    }
                )

        head = pr_payload.get("head") if isinstance(pr_payload.get("head"), dict) else {}
        base = pr_payload.get("base") if isinstance(pr_payload.get("base"), dict) else {}
        return {
            "success": True,
            "repository": f"{owner}/{repo}",
            "pr_number": pr_number,
            "title": pr_payload.get("title", ""),
            "state": pr_payload.get("state", ""),
            "body": str(pr_payload.get("body", "") or "")[:8000],
            "html_url": pr_payload.get("html_url", ""),
            "head_ref": head.get("ref", "") if isinstance(head, dict) else "",
            "base_ref": base.get("ref", "") if isinstance(base, dict) else "",
            "changed_files": changed_files,
            "issue_comments": issue_comments,
        }

    async def _action_github_repo_create(self, *, action: dict[str, Any]) -> dict[str, Any]:
        connection = await self._get_github_connection_or_raise()
        name = str(action.get("name", "")).strip()
        if not name:
            raise ExecutionError("Action 'github.repo.create' requires field 'name'")
        private = bool(action.get("private", True))
        description = str(action.get("description", "")).strip()
        auto_init = bool(action.get("auto_init", True))

        headers = self._github_headers(connection)
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.post(
                "https://api.github.com/user/repos",
                headers=headers,
                json={
                    "name": name,
                    "description": description,
                    "private": private,
                    "auto_init": auto_init,
                },
            )
        payload = self._ensure_github_success(response)
        return {
            "success": True,
            "repository": payload.get("full_name", ""),
            "html_url": payload.get("html_url", ""),
        }

    async def _action_github_pr_comment(
        self,
        *,
        run: RunModel,
        action: dict[str, Any],
    ) -> dict[str, Any]:
        connection = await self._get_github_connection_or_raise()
        owner, repo = self._resolve_github_target(
            run=run,
            action=action,
        )
        pr_number_raw = action.get("pr_number")
        if pr_number_raw is None:
            pr_number_raw = action.get("number")
        try:
            pr_number = int(pr_number_raw)
        except (TypeError, ValueError):
            raise ExecutionError("Action 'github.pr.comment' requires numeric field 'pr_number'") from None
        body = str(action.get("body", "")).strip()
        if not body:
            raise ExecutionError("Action 'github.pr.comment' requires non-empty field 'body'")

        headers = self._github_headers(connection)
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.post(
                f"https://api.github.com/repos/{owner}/{repo}/issues/{pr_number}/comments",
                headers=headers,
                json={"body": body},
            )
        payload = self._ensure_github_success(response)
        return {
            "success": True,
            "repository": f"{owner}/{repo}",
            "pr_number": pr_number,
            "comment_url": payload.get("html_url", ""),
        }

    async def _action_github_workflow_run(
        self,
        *,
        run: RunModel,
        action: dict[str, Any],
    ) -> dict[str, Any]:
        connection = await self._get_github_connection_or_raise()
        owner, repo = self._resolve_github_target(
            run=run,
            action=action,
        )
        workflow_id = str(action.get("workflow_id") or action.get("workflow", "")).strip()
        if not workflow_id:
            raise ExecutionError("Action 'github.workflow.run' requires field 'workflow_id'")

        ref = str(action.get("ref", "")).strip()
        if not ref:
            headers = self._github_headers(connection)
            async with httpx.AsyncClient(timeout=20.0) as client:
                repo_response = await client.get(
                    f"https://api.github.com/repos/{owner}/{repo}",
                    headers=headers,
                )
            repo_payload = self._ensure_github_success(repo_response)
            ref = str(repo_payload.get("default_branch") or "main")

        inputs_raw = action.get("inputs", {})
        inputs = inputs_raw if isinstance(inputs_raw, dict) else {}
        headers = self._github_headers(connection)
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.post(
                f"https://api.github.com/repos/{owner}/{repo}/actions/workflows/{workflow_id}/dispatches",
                headers=headers,
                json={"ref": ref, "inputs": inputs},
            )
        self._ensure_github_success(response)
        return {
            "success": True,
            "repository": f"{owner}/{repo}",
            "workflow_id": workflow_id,
            "ref": ref,
            "workflow_dispatched": True,
        }

    async def _action_github_files_commit(
        self,
        *,
        run: RunModel,
        action: dict[str, Any],
    ) -> dict[str, Any]:
        connection = await self._get_github_connection_or_raise()
        owner, repo = self._resolve_github_target(run=run, action=action)
        branch_name = str(action.get("branch") or action.get("branch_name") or "").strip()
        if not branch_name:
            raise ExecutionError("Action 'github.files.commit' requires field 'branch'")

        file_specs = self._normalize_github_file_specs(action=action)
        if not file_specs:
            raise ExecutionError("Action 'github.files.commit' requires non-empty 'files' payload")

        base_branch = str(action.get("base_branch") or action.get("base") or "").strip() or None
        commit_message = str(action.get("commit_message") or action.get("message") or "").strip()
        headers = self._github_headers(connection)
        async with httpx.AsyncClient(timeout=30.0) as client:
            branch_created, resolved_base_branch = await self._ensure_github_branch(
                client=client,
                headers=headers,
                owner=owner,
                repo=repo,
                branch_name=branch_name,
                base_branch=base_branch,
            )
            committed_files = await self._commit_github_files(
                client=client,
                headers=headers,
                owner=owner,
                repo=repo,
                branch_name=branch_name,
                file_specs=file_specs,
                default_commit_message=commit_message or "chore: update files via Agent Orchestrator",
            )

        return {
            "success": True,
            "repository": f"{owner}/{repo}",
            "branch_name": branch_name,
            "base_branch": resolved_base_branch,
            "branch_created": branch_created,
            "committed_files": committed_files,
            "file_count": len(committed_files),
        }

    async def _action_github_pr_create(
        self,
        *,
        run: RunModel,
        step_model: StepModel,
        action: dict[str, Any],
        llm_content: str,
        prior_outputs: list[str],
    ) -> dict[str, Any]:
        connection = await self._get_github_connection_or_raise()
        owner, repo = self._resolve_github_target(
            run=run,
            action=action,
            additional_texts=(step_model.instruction, llm_content, *prior_outputs),
        )

        file_specs = self._normalize_github_file_specs(action=action)
        if not file_specs:
            readme_content = ""
            raw_readme = action.get("readme_content")
            if isinstance(raw_readme, str) and raw_readme.strip():
                readme_content = raw_readme.strip()
            if not readme_content:
                readme_content = self._extract_readme_content(llm_content, prior_outputs) or ""
            if not readme_content:
                raise ExecutionError(
                    "Action 'github.pr.create' requires 'files', 'readme_content', or markdown README in step output"
                )
            file_specs = [{"path": "README.md", "content": readme_content}]

        pr_title = str(action.get("title") or self._build_pr_title(run.user_task)).strip()
        pr_body = str(action.get("body") or self._build_pr_body(llm_content)).strip()
        branch_name = str(action.get("branch") or self._build_pr_branch_name(run.id, step_model.order)).strip()
        base_branch = str(action.get("base_branch") or action.get("base") or "").strip() or None
        commit_message = str(action.get("commit_message") or action.get("message") or "").strip()
        update_existing = bool(action.get("update_if_exists", True))

        pr_payload = await self._create_github_pr(
            connection=connection,
            owner=owner,
            repo=repo,
            branch_name=branch_name,
            file_specs=file_specs,
            pr_title=pr_title,
            pr_body=pr_body,
            base_branch=base_branch,
            commit_message=commit_message or "chore: update files via Agent Orchestrator",
            update_existing=update_existing,
        )
        return {"success": True, **pr_payload}

    async def _action_github_checks_read(
        self,
        *,
        run: RunModel,
        action: dict[str, Any],
    ) -> dict[str, Any]:
        connection = await self._get_github_connection_or_raise()
        owner, repo = self._resolve_github_target(run=run, action=action)
        headers = self._github_headers(connection)

        pr_number_raw = action.get("pr_number") if action.get("pr_number") is not None else action.get("number")
        ref = str(action.get("ref") or action.get("sha") or "").strip()
        pr_number: int | None = None

        async with httpx.AsyncClient(timeout=30.0) as client:
            if pr_number_raw is not None:
                try:
                    pr_number = int(pr_number_raw)
                except (TypeError, ValueError):
                    raise ExecutionError("Action 'github.checks.read' requires numeric field 'pr_number'") from None
                pr_response = await client.get(
                    f"https://api.github.com/repos/{owner}/{repo}/pulls/{pr_number}",
                    headers=headers,
                )
                pr_payload = self._ensure_github_success(pr_response)
                head = pr_payload.get("head") if isinstance(pr_payload.get("head"), dict) else {}
                ref = str(head.get("sha") or head.get("ref") or "").strip()

            if not ref:
                repo_response = await client.get(
                    f"https://api.github.com/repos/{owner}/{repo}",
                    headers=headers,
                )
                repo_payload = self._ensure_github_success(repo_response)
                ref = str(repo_payload.get("default_branch") or "main")

            status_response = await client.get(
                f"https://api.github.com/repos/{owner}/{repo}/commits/{quote(ref, safe='')}/status",
                headers=headers,
            )
            status_payload = self._ensure_github_success(status_response)

            checks_response = await client.get(
                f"https://api.github.com/repos/{owner}/{repo}/commits/{quote(ref, safe='')}/check-runs",
                headers=headers,
            )
            checks_payload = self._ensure_github_success(checks_response)

        check_runs = []
        raw_runs = checks_payload.get("check_runs") if isinstance(checks_payload, dict) else []
        if isinstance(raw_runs, list):
            for item in raw_runs[:100]:
                if not isinstance(item, dict):
                    continue
                check_runs.append(
                    {
                        "name": str(item.get("name", "") or ""),
                        "status": str(item.get("status", "") or ""),
                        "conclusion": str(item.get("conclusion", "") or ""),
                        "html_url": str(item.get("html_url", "") or ""),
                    }
                )

        combined_state = self._summarize_github_checks(status_payload=status_payload, check_runs=check_runs)
        return {
            "success": True,
            "repository": f"{owner}/{repo}",
            "pr_number": pr_number,
            "ref": ref,
            "combined_state": combined_state,
            "status_state": str(status_payload.get("state", "") or ""),
            "check_runs": check_runs,
            "total_checks": len(check_runs),
        }

    async def _action_github_pr_merge(
        self,
        *,
        run: RunModel,
        action: dict[str, Any],
    ) -> dict[str, Any]:
        connection = await self._get_github_connection_or_raise()
        owner, repo = self._resolve_github_target(run=run, action=action)
        pr_number_raw = action.get("pr_number") if action.get("pr_number") is not None else action.get("number")
        try:
            pr_number = int(pr_number_raw)
        except (TypeError, ValueError):
            raise ExecutionError("Action 'github.pr.merge' requires numeric field 'pr_number'") from None

        if bool(action.get("require_green_checks")):
            checks = await self._action_github_checks_read(
                run=run,
                action={**action, "pr_number": pr_number, "owner": owner, "repo": repo},
            )
            if checks.get("combined_state") != "success":
                raise ExecutionError(
                    f"Cannot merge PR #{pr_number}: required checks are not green ({checks.get('combined_state', 'unknown')})"
                )

        merge_method = str(action.get("merge_method") or "squash").strip().lower()
        headers = self._github_headers(connection)
        payload: dict[str, Any] = {"merge_method": merge_method}
        commit_title = str(action.get("commit_title") or "").strip()
        commit_message = str(action.get("commit_message") or "").strip()
        if commit_title:
            payload["commit_title"] = commit_title
        if commit_message:
            payload["commit_message"] = commit_message

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.put(
                f"https://api.github.com/repos/{owner}/{repo}/pulls/{pr_number}/merge",
                headers=headers,
                json=payload,
            )
        result = self._ensure_github_success(response)
        return {
            "success": True,
            "repository": f"{owner}/{repo}",
            "pr_number": pr_number,
            "merged": bool(result.get("merged", False)),
            "message": str(result.get("message", "") or ""),
            "sha": str(result.get("sha", "") or ""),
        }

    async def _action_system_file_read(self, *, run: RunModel, action: dict[str, Any]) -> dict[str, Any]:
        raw_path = str(action.get("path", "")).strip()
        if not raw_path:
            raise ExecutionError("Action 'system.file.read' requires field 'path'")
        resolved = await self._resolve_workspace_path(run=run, raw_path=raw_path)
        workspace_root = await self._get_workspace_root_for_run(run)
        relative_path = str(resolved.relative_to(workspace_root))
        if not resolved.exists():
            return {
                "success": False,
                "path": relative_path,
                "kind": "missing",
                "error": f"File not found: {resolved}",
                "not_found": True,
            }
        if resolved.is_dir():
            max_entries = int(action.get("max_entries", 200) or 200)
            entries: list[dict[str, str]] = []
            for child in sorted(resolved.iterdir(), key=lambda item: (not item.is_dir(), item.name.lower()))[:max_entries]:
                entries.append(
                    {
                        "name": child.name,
                        "type": "directory" if child.is_dir() else "file",
                    }
                )
            return {
                "success": True,
                "path": relative_path,
                "kind": "directory",
                "entries": entries,
                "truncated": len(entries) >= max_entries,
            }

        encoding = str(action.get("encoding", "utf-8") or "utf-8")
        content = resolved.read_text(encoding=encoding)
        max_chars = int(action.get("max_chars", 12000) or 12000)
        truncated = False
        if max_chars > 0 and len(content) > max_chars:
            content = content[:max_chars]
            truncated = True

        return {
            "success": True,
            "path": relative_path,
            "kind": "file",
            "content": content,
            "truncated": truncated,
        }

    async def _action_system_file_write(self, *, run: RunModel, action: dict[str, Any]) -> dict[str, Any]:
        raw_path = str(action.get("path", "")).strip()
        if not raw_path:
            raise ExecutionError("Action 'system.file.write' requires field 'path'")
        content = action.get("content")
        if not isinstance(content, str):
            raise ExecutionError("Action 'system.file.write' requires string field 'content'")

        resolved = await self._resolve_workspace_path(run=run, raw_path=raw_path)
        resolved.parent.mkdir(parents=True, exist_ok=True)
        encoding = str(action.get("encoding", "utf-8") or "utf-8")
        resolved.write_text(content, encoding=encoding)

        workspace_root = await self._get_workspace_root_for_run(run)
        return {
            "success": True,
            "path": str(resolved.relative_to(workspace_root)),
            "bytes_written": len(content.encode(encoding)),
        }

    async def _action_system_shell_run(self, *, run: RunModel, action: dict[str, Any]) -> dict[str, Any]:
        command = str(action.get("command", "")).strip()
        if not command:
            raise ExecutionError("Action 'system.shell.run' requires field 'command'")

        workspace_root = await self._get_workspace_root_for_run(run)
        cwd_raw = str(action.get("cwd", "")).strip()
        cwd = self._get_project_base_dir(run=run, workspace_root=workspace_root)
        if cwd_raw:
            cwd = await self._resolve_workspace_path(run=run, raw_path=cwd_raw, must_exist=True)
            if not cwd.is_dir():
                raise ExecutionError(f"Shell cwd is not a directory: {cwd}")

        timeout_seconds = int(action.get("timeout_seconds", 60) or 60)
        process = await asyncio.create_subprocess_shell(
            command,
            cwd=str(cwd),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=max(timeout_seconds, 1))
        except TimeoutError:
            process.kill()
            await process.wait()
            raise ExecutionError(f"Shell command timed out after {timeout_seconds}s") from None

        stdout_text = stdout.decode("utf-8", errors="replace")
        stderr_text = stderr.decode("utf-8", errors="replace")
        return {
            "success": process.returncode == 0,
            "command": command,
            "return_code": process.returncode,
            "stdout": stdout_text[:12000],
            "stderr": stderr_text[:12000],
            "cwd": str(cwd),
        }

    async def _action_system_network_fetch(self, *, action: dict[str, Any]) -> dict[str, Any]:
        url = str(action.get("url", "")).strip()
        if not url:
            raise ExecutionError("Action 'system.network.fetch' requires field 'url'")
        method = str(action.get("method", "GET") or "GET").upper()
        if method not in {"GET", "POST"}:
            raise ExecutionError("Action 'system.network.fetch' supports only GET and POST methods")

        headers_raw = action.get("headers")
        headers = headers_raw if isinstance(headers_raw, dict) else {}
        body_raw = action.get("body")

        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.request(
                method,
                url,
                headers={str(k): str(v) for k, v in headers.items()},
                json=body_raw if method == "POST" else None,
            )
        text = response.text
        return {
            "success": response.status_code < 400,
            "status_code": response.status_code,
            "url": str(response.url),
            "body": text[:12000],
        }

    async def _action_platform_runs_view(self, *, run: RunModel, action: dict[str, Any]) -> dict[str, Any]:
        limit = int(action.get("limit", 20) or 20)
        limit = max(min(limit, 100), 1)

        stmt = select(RunModel).order_by(RunModel.created_at.desc()).limit(limit)
        if run.workspace_id:
            stmt = stmt.where(RunModel.workspace_id == run.workspace_id)
        result = await self.session.execute(stmt)
        rows = result.scalars().all()
        return {
            "success": True,
            "runs": [
                {
                    "id": row.id,
                    "status": str(row.status),
                    "created_at": row.created_at.isoformat() if row.created_at else None,
                    "updated_at": row.updated_at.isoformat() if row.updated_at else None,
                }
                for row in rows
            ],
        }

    async def _action_platform_logs_view(self, *, run: RunModel, action: dict[str, Any]) -> dict[str, Any]:
        run_id = str(action.get("run_id") or run.id)
        limit = int(action.get("limit", 50) or 50)
        limit = max(min(limit, 200), 1)
        result = await self.session.execute(
            select(LogEventModel)
            .where(LogEventModel.run_id == run_id)
            .order_by(LogEventModel.created_at.desc())
            .limit(limit)
        )
        rows = result.scalars().all()
        return {
            "success": True,
            "run_id": run_id,
            "logs": [
                {
                    "level": row.level,
                    "event_type": row.event_type,
                    "message": row.message,
                    "created_at": row.created_at.isoformat() if row.created_at else None,
                }
                for row in rows
            ],
        }

    async def _action_platform_artifacts_view(self, *, run: RunModel, action: dict[str, Any]) -> dict[str, Any]:
        run_id = str(action.get("run_id") or run.id)
        limit = int(action.get("limit", 50) or 50)
        limit = max(min(limit, 200), 1)
        result = await self.session.execute(
            select(ArtifactModel)
            .where(ArtifactModel.run_id == run_id)
            .order_by(ArtifactModel.created_at.desc())
            .limit(limit)
        )
        rows = result.scalars().all()
        return {
            "success": True,
            "run_id": run_id,
            "artifacts": [
                {
                    "id": row.id,
                    "path": row.path,
                    "mime_type": row.mime_type,
                    "size_bytes": row.size_bytes,
                    "created_at": row.created_at.isoformat() if row.created_at else None,
                }
                for row in rows
            ],
        }

    async def _action_platform_artifact_create(
        self,
        *,
        run: RunModel,
        step_model: StepModel,
        action: dict[str, Any],
        llm_content: str,
    ) -> dict[str, Any]:
        raw_filename = str(action.get("filename") or action.get("path") or "").strip()
        filename = self._normalize_artifact_filename(
            raw_filename or self._default_requested_artifact_filename(step_model=step_model)
        )
        content = action.get("content")
        if not isinstance(content, str) or not content.strip():
            content = action.get("markdown")
        if not isinstance(content, str) or not content.strip():
            raise ExecutionError("Action 'platform.artifact.create' requires non-empty string field 'content'")

        mime_type = str(action.get("mime_type") or "").strip()
        if not mime_type:
            mime_type = "text/markdown" if filename.lower().endswith(".md") else "text/plain"
        if mime_type == "text/markdown" and self._step_requests_downloadable_artifact(run=run, step_model=step_model):
            content = self._build_requested_artifact_markdown(
                run=run,
                step_model=step_model,
                step_output=self._extract_agent_output_payload(llm_content),
                final_content=llm_content,
                fallback_markdown=content,
            ) or content
        return self._create_generated_artifact(
            run=run,
            step_model=step_model,
            filename=filename,
            content=content,
            mime_type=mime_type,
            metadata={"kind": "generated_report"},
            tags=["generated", "report"],
        )

    async def _action_platform_approvals_handle(self, *, action: dict[str, Any]) -> dict[str, Any]:
        approval_id = str(action.get("approval_id", "")).strip()
        if not approval_id:
            raise ExecutionError("Action 'platform.approvals.handle' requires field 'approval_id'")

        decision = str(action.get("decision", "approve")).strip().lower()
        reviewer = str(action.get("reviewer", "agent")).strip()
        comment = str(action.get("comment", "")).strip()

        approval_service = ApprovalService(self.session)
        if decision in {"approve", "approved"}:
            approval = await approval_service.approve(approval_id, reviewer=reviewer, comment=comment)
        elif decision in {"reject", "rejected"}:
            approval = await approval_service.reject(approval_id, reviewer=reviewer, reason=comment)
        else:
            raise ExecutionError("Action 'platform.approvals.handle' decision must be approve|reject")
        if not approval:
            raise ExecutionError(f"Approval '{approval_id}' not found")

        return {
            "success": True,
            "approval_id": approval.id,
            "status": str(approval.status),
            "reviewer": approval.reviewer or "",
        }

    async def _get_workspace_root_for_run(self, run: RunModel) -> Path:
        if run.workspace_id:
            result = await self.session.execute(
                select(WorkspaceModel).where(WorkspaceModel.id == run.workspace_id)
            )
            workspace = result.scalar_one_or_none()
            if workspace and workspace.root_directory:
                return Path(workspace.root_directory).resolve()
        raise ExecutionError("Run has no workspace root configured for filesystem actions")

    async def _resolve_workspace_path(
        self,
        *,
        run: RunModel,
        raw_path: str,
        must_exist: bool = False,
    ) -> Path:
        workspace_root = await self._get_workspace_root_for_run(run)
        candidate = Path(raw_path)
        base_dir = self._get_project_base_dir(run=run, workspace_root=workspace_root)
        resolved_candidates = self._resolve_workspace_path_candidates(
            candidate=candidate,
            workspace_root=workspace_root,
            base_dir=base_dir,
        )
        if not resolved_candidates:
            raise ExecutionError(f"Path '{raw_path}' is outside workspace root")

        if must_exist:
            for resolved in resolved_candidates:
                if resolved.exists():
                    return resolved
            raise ExecutionError(f"Path does not exist: {resolved_candidates[0]}")

        return resolved_candidates[0]

    def _resolve_workspace_path_candidates(
        self,
        *,
        candidate: Path,
        workspace_root: Path,
        base_dir: Path,
    ) -> list[Path]:
        candidates: list[Path] = []
        if candidate.is_absolute():
            candidates.append(candidate.resolve())
        else:
            for root in (base_dir, workspace_root):
                normalized = self._normalize_root_prefixed_relative_path(candidate=candidate, root=root)
                if normalized is not None:
                    candidates.append(normalized)
            candidates.append((base_dir / candidate).resolve())
            if base_dir != workspace_root:
                candidates.append((workspace_root / candidate).resolve())

        unique: list[Path] = []
        for resolved in candidates:
            if resolved != workspace_root and workspace_root not in resolved.parents:
                continue
            if resolved not in unique:
                unique.append(resolved)
        return unique

    def _normalize_root_prefixed_relative_path(self, *, candidate: Path, root: Path) -> Path | None:
        raw_parts = tuple(part for part in candidate.parts if part not in {"", "."})
        if not raw_parts:
            return None

        root_parts = tuple(part for part in root.parts if part not in {"", root.anchor})
        for start_index in range(len(root_parts)):
            suffix = root_parts[start_index:]
            if len(suffix) > len(raw_parts):
                continue
            if tuple(raw_parts[: len(suffix)]) != suffix:
                continue
            remainder = raw_parts[len(suffix) :]
            normalized = root.joinpath(*remainder) if remainder else root
            return normalized.resolve()
        return None

    def _get_project_base_dir(self, *, run: RunModel, workspace_root: Path) -> Path:
        config = run.config if isinstance(run.config, dict) else {}
        project_context = config.get("project_context")
        if not isinstance(project_context, dict):
            return workspace_root
        working_directory = str(project_context.get("working_directory", "")).strip()
        if not working_directory:
            return workspace_root
        candidate = (workspace_root / working_directory).resolve()
        if candidate == workspace_root or workspace_root in candidate.parents:
            return candidate
        return workspace_root

    def _run_uses_local_project(self, run: RunModel) -> bool:
        config = run.config if isinstance(run.config, dict) else {}
        project_context = config.get("project_context")
        if not isinstance(project_context, dict):
            return False
        return str(project_context.get("source_type", "")).strip() == "local_path"

    def _action_references_current_project(self, action: dict[str, Any]) -> bool:
        placeholders = {
            "current/project",
            "current/repo",
            "current_repository",
            "current-repository",
            "current project",
            "repo",
            "repository",
            "project",
        }
        for key in ("repository", "path", "owner", "repo"):
            value = action.get(key)
            if not isinstance(value, str):
                continue
            normalized = value.strip().lower()
            if normalized in placeholders:
                return True
        return False

    async def _get_github_connection_or_raise(self) -> GitHubConnectionModel:
        connection = await self._get_latest_github_connection()
        if not connection:
            raise ExecutionError("No connected GitHub account found. Connect GitHub in Settings first.")
        # Scope can be missing for some OAuth responses; in that case
        # rely on real GitHub API authorization errors instead of blocking early.
        if connection.scope and not self._has_repo_scope(connection.scope):
            raise ExecutionError("Connected GitHub account token has insufficient repo scope.")
        return connection

    def _github_headers(self, connection: GitHubConnectionModel) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {connection.access_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "agent-orchestrator",
        }

    def _resolve_github_target(
        self,
        *,
        run: RunModel,
        action: dict[str, Any],
        additional_texts: tuple[str, ...] = (),
    ) -> tuple[str, str]:
        owner_raw = action.get("owner")
        repo_raw = action.get("repo")
        if isinstance(owner_raw, str) and isinstance(repo_raw, str):
            owner = owner_raw.strip()
            repo = repo_raw.strip()
            if owner and repo:
                return owner, repo

        for key in ("repository", "repository_url", "repo_url"):
            value = action.get(key)
            if not isinstance(value, str):
                continue
            parsed = self._parse_repo_reference_value(value)
            if parsed:
                return parsed

        parsed = self._extract_github_repo_ref(run.user_task, *additional_texts)
        if parsed:
            return parsed
        raise ExecutionError("Cannot resolve GitHub repository for action")

    def _parse_repo_reference_value(self, value: str) -> tuple[str, str] | None:
        raw = value.strip()
        if not raw:
            return None
        if "/" in raw and "github.com" not in raw and " " not in raw:
            owner, repo = raw.split("/", 1)
            owner = owner.strip()
            repo = repo.strip()
            if owner and repo:
                return owner, repo
        return self._extract_github_repo_ref(raw)

    def _resolve_step_max_tokens(self, agent: AgentSchema) -> int:
        # Defensive cap to prevent provider-side hard failures for oversized completions.
        hard_cap = 8192
        try:
            requested = int(agent.model_profile.max_tokens)
        except (TypeError, ValueError):
            requested = 4096

        if requested <= 0:
            requested = 4096

        policy_cap = 0
        try:
            policy_cap = int(agent.policies.get("max_tokens_per_step", 0))
        except (TypeError, ValueError):
            policy_cap = 0

        if policy_cap > 0:
            return max(min(requested, policy_cap, hard_cap), 1)
        return max(min(requested, hard_cap), 1)

    def _persist_artifact_file(self, *, run_id: str, step_id: str, content: str) -> bool:
        settings = get_settings()
        base_dir = settings.artifacts_dir.resolve()
        relative = Path("runs") / run_id / "steps" / step_id / "output.md"
        target = (base_dir / relative).resolve()

        if target != base_dir and base_dir not in target.parents:
            return False

        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            return True
        except OSError:
            return False

    def _persist_named_artifact_file(
        self,
        *,
        run_id: str,
        step_id: str,
        filename: str,
        content: str,
    ) -> tuple[str, bool]:
        settings = get_settings()
        base_dir = settings.artifacts_dir.resolve()
        relative = Path("runs") / run_id / "steps" / step_id / filename
        target = (base_dir / relative).resolve()

        if target != base_dir and base_dir not in target.parents:
            return str(relative), False

        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            return str(relative), True
        except OSError:
            return str(relative), False

    def _record_text_artifact(
        self,
        *,
        run_id: str,
        step_id: str,
        filename: str,
        content: str,
        mime_type: str,
        emitter: EventEmitter | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        path, persisted = self._persist_named_artifact_file(
            run_id=run_id,
            step_id=step_id,
            filename=filename,
            content=content,
        )
        self.session.add(
            ArtifactModel(
                id=_uuid(),
                step_id=step_id,
                run_id=run_id,
                path=path,
                mime_type=mime_type,
                size_bytes=len(content.encode("utf-8")),
                metadata_json={"persisted_to_disk": persisted, **(metadata or {})},
            )
        )
        if emitter is not None:
            emitter.emit(
                EventType.ARTIFACT_CREATED,
                run_id=run_id,
                step_id=step_id,
                payload={"path": path, "mime_type": mime_type, "persisted_to_disk": persisted},
            )

    def _record_diagnostic_artifact(
        self,
        *,
        run_id: str,
        step_id: str,
        step_model: StepModel,
        error: str,
        llm_contents: list[str],
        output_data: dict[str, Any],
        emitter: EventEmitter | None = None,
    ) -> None:
        payload = {
            "error": error,
            "instruction": step_model.instruction,
            "llm_turns": llm_contents,
            "output_data": output_data,
        }
        self._record_text_artifact(
            run_id=run_id,
            step_id=step_id,
            filename="error.json",
            content=json.dumps(payload, ensure_ascii=False, indent=2),
            mime_type="application/json",
            emitter=emitter,
        )

    async def _invoke_agent_turn(
        self,
        *,
        run_id: str,
        step_model: StepModel,
        messages: list[Any],
        agent: AgentSchema,
        emitter: EventEmitter,
        budget_guard: BudgetGuard | None,
        turn_index: int,
        policy_engine: PolicyEngine,
    ) -> Any:
        try:
            resolved_max_tokens = self._resolve_step_max_tokens(agent)
            provider_kwargs = await self._resolve_agent_llm_kwargs(agent)
            import logging as _logging
            _llm_log = _logging.getLogger("llm_debug")
            _llm_log.warning(
                "LLM CALL: agent=%s model=%s provider_id=%s kwargs_keys=%s _claude_cli=%s",
                agent.name, agent.model_profile.model_name,
                getattr(agent, "provider_id", "N/A"),
                list(provider_kwargs.keys()),
                provider_kwargs.get("_claude_cli"),
            )
            response = await self.llm.complete(
                messages=messages,
                model=agent.model_profile.model_name,
                temperature=agent.model_profile.temperature,
                max_tokens=resolved_max_tokens,
                **provider_kwargs,
            )
        except LLMError as exc:
            raise ExecutionError(str(exc)) from exc
        except Exception as exc:
            raise ExecutionError(str(exc)) from exc

        post_policy = policy_engine.post_check(
            {
                "tokens_out": response.usage.tokens_out,
                "cost": response.usage.cost,
            }
        )
        if not post_policy.allowed:
            raise ExecutionError("; ".join(post_policy.violations))

        emitter.emit(
            EventType.LLM_INVOKED,
            run_id=run_id,
            step_id=step_model.id,
            payload={
                "model": response.model,
                "tokens_in": response.usage.tokens_in,
                "tokens_out": response.usage.tokens_out,
                "cost": response.usage.cost,
                "turn_index": turn_index + 1,
            },
        )

        self.session.add(
            LedgerEventModel(
                id=_uuid(),
                run_id=run_id,
                step_id=step_model.id,
                tokens_in=response.usage.tokens_in,
                tokens_out=response.usage.tokens_out,
                cost=response.usage.cost,
                provider=response.usage.provider,
                model=response.usage.model,
            )
        )

        self._record_text_artifact(
            run_id=run_id,
            step_id=step_model.id,
            filename=f"turn-{turn_index + 1}.md",
            content=response.content,
            mime_type="text/markdown",
            emitter=emitter,
            metadata={"turn_index": turn_index + 1},
        )

        if budget_guard:
            budget_status = budget_guard.record_cost(response.usage.cost)
            if budget_status.alert_level in (BudgetAlertLevel.WARNING, BudgetAlertLevel.CRITICAL):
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
                raise ExecutionError("Run budget exceeded")

        return response

    def _step_requests_downloadable_artifact(self, *, run: RunModel, step_model: StepModel) -> bool:
        if self._normalize_governance_label(step_model.agent_name) in self.GOVERNANCE_AGENT_NAMES:
            return False

        texts = [
            str(step_model.title or "").strip().lower(),
            str(step_model.instruction or "").strip().lower(),
            str(getattr(run, "user_task", "") or "").strip().lower(),
        ]
        combined = "\n".join(text for text in texts if text)
        if not combined:
            return False

        report_markers = (
            "отчет",
            "отчёт",
            "report",
            "review report",
            "findings report",
        )
        file_markers = (
            "markdown",
            "md",
            "файл",
            "artifact",
            "артефакт",
            "скачать",
            "download",
            "отдельным файлом",
            "в формате markdown",
        )
        return any(marker in combined for marker in report_markers) and any(
            marker in combined for marker in file_markers
        )

    def _allows_validation_only_terminal_outcome(self, *, run: RunModel) -> bool:
        config = run.config if isinstance(run.config, dict) else {}
        if bool(config.get("allow_validation_without_implementation")):
            return True

        task_text = str(getattr(run, "user_task", "") or "")
        task_intent = str(config.get("task_intent") or classify_task_intent(task_text)).strip().lower()
        return task_intent in {"review", "qa"}

    def _step_turn_limit(self, *, run: RunModel, agent: AgentSchema, step_model: StepModel) -> int:
        candidates: list[Any] = [
            (run.config or {}).get("step_max_turns") if isinstance(run.config, dict) else None,
            agent.policies.get("max_internal_turns") if isinstance(agent.policies, dict) else None,
            3,
        ]
        for raw in candidates:
            try:
                value = int(raw)
            except (TypeError, ValueError):
                continue
            if value > 0:
                return min(value, 10)
        return 3

    async def _resolve_agent_llm_kwargs(self, agent: AgentSchema) -> dict[str, Any]:
        provider_id = str(getattr(agent, "provider_id", "") or "").strip()
        if not provider_id:
            return {}

        provider_service = ProviderService(self.session)
        completion_config = await provider_service.build_completion_config(
            provider_id=provider_id,
            requested_model_name=agent.model_profile.model_name,
        )
        normalized_model = str(completion_config.pop("model", "") or "").strip()
        if normalized_model:
            agent.model_profile.model_name = normalized_model
        return completion_config

    def _build_internal_turn_guidance(
        self,
        *,
        run: RunModel,
        step_model: StepModel,
        turn_index: int,
        last_step_output: dict[str, Any],
        last_action_results: list[dict[str, Any]],
    ) -> str:
        if turn_index <= 0 or not last_action_results:
            return ""

        action_types = [
            str(item.get("type", "")).strip()
            for item in last_action_results
            if isinstance(item, dict)
        ]
        repeated_repo_read = action_types and all(action_type == "github.repo.read" for action_type in action_types)

        guidance_parts: list[str] = [
            "Runtime note: you already have the previous action results in context. "
            "Use them to produce the final answer instead of repeating the same read-only action."
        ]

        if repeated_repo_read:
            repo_names = [
                str(item.get("repository", "")).strip()
                for item in last_action_results
                if isinstance(item, dict) and item.get("repository")
            ]
            repo_name = repo_names[0] if repo_names else ""
            guidance_parts.append(
                "Do not call `github.repo.read` again for the same repository unless you need a different path "
                "that was not returned before."
            )
            if repo_name:
                guidance_parts.append(f"Repository data already loaded: `{repo_name}`.")

        if self._is_pull_request_step(step_model.instruction):
            guidance_parts.append(
                "This is a Pull Request task. Return final README markdown in `readme_md` "
                "or return action `github.pr.create` with non-empty `readme_content`."
            )
        elif self._step_requests_downloadable_artifact(run=run, step_model=step_model):
            guidance_parts.append(
                "The user explicitly requested a downloadable report file. "
                "Create it via `platform.artifact.create`; plain prose in the final answer is not sufficient."
            )
        elif self._is_pull_request_review_step(step_model.instruction, run.user_task):
            guidance_parts.append(
                "This is a Pull Request review task. Do not stop after repository metadata. "
                "Use PR details/files to produce a substantive review with findings, risks, and recommendation."
            )
        else:
            guidance_parts.append(
                "If no more external reads are required, return the substantive task result now."
            )

        if "action_results" in last_step_output:
            guidance_parts.append(
                "The previous action results are sufficient context for the next answer."
            )

        return "\n".join(guidance_parts)

    def _should_continue_agent_step_turn(
        self,
        *,
        run: RunModel,
        step_model: StepModel,
        step_output: dict[str, Any],
        llm_content: str,
        action_results: list[dict[str, Any]],
    ) -> bool:
        requires_implementation_output = self._step_requires_implementation_output(
            run=run,
            step_model=step_model,
        )
        if requires_implementation_output and not self._has_execution_side_effect_signal(
            step_output=step_output,
            action_results=action_results,
        ):
            return True

        if not action_results:
            return False

        if self._extract_readme_content(llm_content, []):
            return False
        if "tests_passed" in step_output:
            return False
        if step_output.get("pr_created") is True:
            return False

        action_types = {
            str(item.get("type", "")).strip()
            for item in action_results
            if isinstance(item, dict)
        }
        read_only_actions = {
            "github.repo.read",
            "system.file.read",
            "system.network.fetch",
            "platform.runs.view",
            "platform.logs.view",
            "platform.artifacts.view",
        }
        if self._is_pull_request_step(step_model.instruction):
            return True
        if self._is_pull_request_review_step(step_model.instruction, run.user_task):
            return not self._has_substantive_step_result(
                step_output=step_output,
                llm_content=llm_content,
                run_task=run.user_task,
            )
        return bool(action_types) and action_types <= read_only_actions and not self._has_substantive_step_result(
            step_output=step_output,
            llm_content=llm_content,
            run_task=run.user_task,
        )

    def _step_requires_implementation_output(self, *, run: RunModel, step_model: StepModel) -> bool:
        input_data = step_model.input_data if isinstance(step_model.input_data, dict) else {}
        if str(input_data.get("phase", "")).strip() != "execution":
            return False
        if self._classify_execution_agent_kind(step_model.agent_name) in {"qa", "review"}:
            return False

        step_scope = " ".join(
            filter(
                None,
                [
                    step_model.title or "",
                    step_model.instruction or "",
                ],
            )
        ).lower()
        run_scope = " ".join(
            filter(
                None,
                [
                    getattr(run, "user_task", "") or "",
                    step_model.agent_name or "",
                ],
            )
        ).lower()

        implementation_markers = ("реализ", "implement", "внедр", "build", "созд", "доработ", "исправ")
        architecture_markers = ("архитект", "design", "blueprint", "проектирован")
        review_markers = ("code review", "review", "qa", "тест", "провер")

        if any(marker in step_scope for marker in review_markers) and not any(
            marker in step_scope for marker in implementation_markers
        ):
            return False
        if any(marker in step_scope for marker in architecture_markers) and not any(
            marker in step_scope for marker in implementation_markers
        ):
            return False

        if any(marker in step_scope for marker in implementation_markers):
            return True

        if any(marker in run_scope for marker in architecture_markers) and not any(
            marker in run_scope for marker in implementation_markers
        ):
            return False

        if any(marker in run_scope for marker in implementation_markers):
            return True

        return self._classify_execution_agent_kind(step_model.agent_name) == "implementation"

    def _has_execution_side_effect_signal(
        self,
        *,
        step_output: dict[str, Any],
        action_results: list[dict[str, Any]],
    ) -> bool:
        action_types = {
            str(item.get("type", "")).strip()
            for item in action_results
            if isinstance(item, dict)
        }
        if action_types & {
            "system.file.write",
            "system.shell.run",
            "github.pr.create",
            "github.workflow.run",
        }:
            return True

        meaningful_execution_keys = {
            "written_files",
            "changed_files",
            "files_created",
            "files_updated",
            "implementation_completed",
            "tests_passed",
        }
        return any(step_output.get(key) not in (None, "", [], {}) for key in meaningful_execution_keys)

    def _diagnose_non_final_execution_step(
        self,
        *,
        run: RunModel,
        step_model: StepModel,
        last_step_output: dict[str, Any],
    ) -> str | None:
        if not self._step_requires_implementation_output(run=run, step_model=step_model):
            return None

        action_results = last_step_output.get("action_results")
        normalized_actions = {
            str(item.get("type", "")).strip()
            for item in action_results
            if isinstance(action_results, list) and isinstance(item, dict)
        }
        if normalized_actions and normalized_actions <= {
            "github.repo.read",
            "github.pr.read",
            "system.file.read",
            "system.network.fetch",
            "platform.runs.view",
            "platform.logs.view",
            "platform.artifacts.view",
        }:
            return (
                "Implementation step stayed in read-only mode without changing project files. "
                "The assigned executor must continue after inspection and perform real implementation actions "
                "(for example `system.file.write` or `system.shell.run`)."
            )

        result = last_step_output.get("result")
        decision = last_step_output.get("decision")
        if (
            isinstance(result, dict)
            and any(key in result for key in ("architecture", "implementation_blueprint"))
            and isinstance(decision, dict)
        ):
            target = decision.get("target")
            if isinstance(target, dict) and any(target.get(key) for key in ("agent", "agent_key", "instruction")):
                return (
                    "Implementation step returned another plan/handoff instead of code changes. "
                    "The executor must not delegate further work from an implementation step; it must modify the project."
                )

        return None

    def _has_substantive_step_result(
        self,
        *,
        step_output: dict[str, Any],
        llm_content: str,
        run_task: str,
    ) -> bool:
        action_results = step_output.get("action_results")
        if isinstance(action_results, list):
            action_types = {
                str(item.get("type", "")).strip()
                for item in action_results
                if isinstance(item, dict)
            }
            if action_types and action_types <= {
                "github.repo.read",
                "github.pr.read",
                "system.file.read",
                "system.network.fetch",
                "platform.runs.view",
                "platform.logs.view",
                "platform.artifacts.view",
            }:
                meaningful_non_action_keys = {
                    key
                    for key, value in step_output.items()
                    if key not in {"content", "summary", "actions", "action_results"} and value not in (None, "", [], {})
                }
                if not meaningful_non_action_keys:
                    parsed = self._parse_json_object((llm_content or "").strip())
                    if isinstance(parsed, dict):
                        parsed_keys = set(parsed.keys())
                        if parsed_keys <= {"summary", "actions", "content"}:
                            return False
                    declared_actions = self._extract_declared_actions(step_output, llm_content)
                    declared_action_types = {
                        str(item.get("type", "")).strip()
                        for item in declared_actions
                        if isinstance(item, dict)
                    }
                    if declared_action_types and declared_action_types <= action_types:
                        extracted_markdown = self._extract_markdown_from_text((llm_content or "").strip())
                        if not extracted_markdown:
                            return False
                if self._is_read_only_context_collection_result(
                    step_output=step_output,
                    llm_content=llm_content,
                    action_types=action_types,
                ):
                    return False

        meaningful_keys = {
            key
            for key, value in step_output.items()
            if key not in {"content", "summary", "actions", "action_results"} and value not in (None, "", [], {})
        }
        if meaningful_keys:
            return True

        content = (llm_content or "").strip()
        if self._extract_markdown_from_text(content):
            return True

        stripped = content.lower()
        task_text = (run_task or "").strip().lower()
        return bool(stripped and stripped != task_text and "<tool_call>" not in stripped)

    def _is_read_only_context_collection_result(
        self,
        *,
        step_output: dict[str, Any],
        llm_content: str,
        action_types: set[str],
    ) -> bool:
        if not action_types or action_types - {
            "github.repo.read",
            "github.pr.read",
            "system.file.read",
            "system.network.fetch",
            "platform.runs.view",
            "platform.logs.view",
            "platform.artifacts.view",
        }:
            return False

        payload = step_output if isinstance(step_output, dict) else {}
        if payload.get("version") != "agent_result_v1":
            parsed = self._parse_json_object((llm_content or "").strip())
            if not isinstance(parsed, dict):
                return False
            payload = parsed

        result = payload.get("result")
        decision = payload.get("decision")
        if not isinstance(result, dict) or not isinstance(decision, dict):
            return False

        verdict = self._normalize_review_verdict(result.get("verdict"))
        status = str(payload.get("status", "")).strip().lower()
        decision_type = str(decision.get("type", "")).strip().lower()
        if verdict != "blocked" and status not in {"blocked", "needs_retry"}:
            return False
        if decision_type not in {"complete_step", "blocked", "needs_retry"}:
            return False

        if any(result.get(key) for key in ("findings", "inline_comments", "required_fixes", "strengths")):
            return False

        context_gaps = result.get("context_gaps")
        open_questions = result.get("open_questions")
        has_missing_context = (
            isinstance(context_gaps, list) and any(str(item).strip() for item in context_gaps)
        ) or (
            isinstance(open_questions, list) and any(str(item).strip() for item in open_questions)
        )
        if not has_missing_context:
            return False

        target = decision.get("target")
        followup_instruction = str(target.get("instruction", "")).strip() if isinstance(target, dict) else ""
        if followup_instruction and any(
            marker in followup_instruction.lower()
            for marker in ("прочит", "read", "inspect", "analy", "получ", "fetch")
        ):
            return True

        summary = str(payload.get("summary", "")).strip().lower()
        return any(marker in summary for marker in ("начат", "collect", "getting", "reading", "выполняется чтение"))

    def _is_pull_request_review_step(self, *texts: str) -> bool:
        combined = "\n".join(text for text in texts if isinstance(text, str)).lower()
        if not combined:
            return False
        if "/pull/" in combined or self._extract_github_pr_ref(combined) is not None:
            return True
        markers = (
            "review pr",
            "review pull request",
            "ревью pr",
            "ревью pull request",
            "проведи ревью пр",
            "проведи ревью pr",
            "проведи ревью pull request",
            "проведи review",
        )
        return any(marker in combined for marker in markers)

    def _derive_output_summary(self, output_data: dict[str, Any], fallback_content: str) -> str:
        for key in ("summary", "comment", "content"):
            value = output_data.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()[:500]
        return (fallback_content or "").strip()[:500]

    def _evaluate_quality_gate(
        self,
        *,
        run: RunModel,
        step_model: StepModel,
        step_output: dict[str, Any],
        final_content: str,
    ) -> tuple[bool, str, str | None]:
        config = run.config if isinstance(run.config, dict) else {}
        gates = config.get("quality_gates")
        if not isinstance(gates, dict) or not gates.get("enabled"):
            return True, "", None

        from libs.observability.evaluator import StepEvaluator

        contract_errors: list[str] = []
        required_output_keys = gates.get("required_output_keys", [])
        if isinstance(required_output_keys, list):
            missing_keys = [
                str(key)
                for key in required_output_keys
                if str(key).strip() and not step_output.get(str(key))
            ]
            if missing_keys:
                contract_errors.append(f"Missing required output keys: {', '.join(missing_keys)}")

        min_output_chars = int(gates.get("min_output_chars", 0) or 0)
        stripped_content = final_content.strip()
        if min_output_chars > 0 and len(stripped_content) < min_output_chars:
            contract_errors.append(
                f"Output is too short for quality gate ({len(stripped_content)} < {min_output_chars})"
            )

        evaluator = StepEvaluator()
        evaluation = evaluator.evaluate(final_content, contract_errors=contract_errors or None)
        min_overall_score = float(gates.get("min_overall_score", 0.0) or 0.0)
        if min_overall_score > 0 and evaluation.overall_score < min_overall_score:
            contract_errors.append(
                f"Overall quality score {evaluation.overall_score:.1f} is below required {min_overall_score:.1f}"
            )

        if contract_errors:
            gate_name = str(gates.get("profile_name") or "default")
            return False, "failed", f"Quality gate '{gate_name}' failed: {'; '.join(contract_errors)}"
        return True, "passed", None

    async def _get_completed_step_contents(self, run_id: str, before_order: int | None = None) -> list[str]:
        stmt = (
            select(StepModel)
            .where(
                StepModel.run_id == run_id,
                StepModel.status == StepStatus.COMPLETED,
            )
            .order_by(StepModel.order.asc())
        )
        if before_order is not None:
            stmt = stmt.where(StepModel.order < before_order)
        result = await self.session.execute(stmt)
        contents: list[str] = []
        for step in result.scalars().all():
            output_data = step.output_data if isinstance(step.output_data, dict) else {}
            content = output_data.get("content")
            fallback = content if isinstance(content, str) else ""
            rendered = self._render_step_output_for_context(
                output_data=output_data,
                fallback_content=fallback,
            )
            if rendered:
                contents.append(rendered)
        return contents

    async def _has_incomplete_predecessors(self, *, run_id: str, step_model: StepModel) -> bool:
        result = await self.session.execute(
            select(StepModel.id)
            .where(
                StepModel.run_id == run_id,
                StepModel.order < step_model.order,
                StepModel.status != StepStatus.COMPLETED,
            )
            .limit(1)
        )
        return result.scalar_one_or_none() is not None

    async def _has_incomplete_steps(self, run_id: str) -> bool:
        result = await self.session.execute(
            select(StepModel.id)
            .where(
                StepModel.run_id == run_id,
                StepModel.status != StepStatus.COMPLETED,
            )
            .limit(1)
        )
        return result.scalar_one_or_none() is not None

    def _render_step_output_for_context(
        self,
        *,
        output_data: dict[str, Any],
        fallback_content: str,
    ) -> str:
        if output_data:
            try:
                return json.dumps(output_data, ensure_ascii=False, sort_keys=True)
            except Exception:
                return str(output_data)
        return fallback_content

    async def _get_latest_node_executions(
        self,
        run_id: str,
    ) -> dict[str, PipelineNodeExecutionModel]:
        result = await self.session.execute(
            select(PipelineNodeExecutionModel)
            .where(PipelineNodeExecutionModel.pipeline_run_id == run_id)
            .order_by(PipelineNodeExecutionModel.created_at.desc())
        )
        latest: dict[str, PipelineNodeExecutionModel] = {}
        for row in result.scalars().all():
            if row.node_id not in latest:
                latest[row.node_id] = row
        return latest

    async def _next_step_order(self, run_id: str) -> int:
        result = await self.session.execute(
            select(StepModel).where(StepModel.run_id == run_id).order_by(StepModel.order.desc())
        )
        latest = result.scalars().first()
        if not latest:
            return 0
        return int(latest.order) + 1

    async def _record_node_execution(
        self,
        *,
        run_id: str,
        node_id: str,
        status: str,
        input_payload: dict[str, Any],
        output_payload: dict[str, Any],
        error_payload: dict[str, Any],
        agent_id: str | None = None,
    ) -> None:
        now = datetime.now(UTC)
        row = PipelineNodeExecutionModel(
            id=_uuid(),
            pipeline_run_id=run_id,
            node_id=node_id,
            agent_id=agent_id,
            status=status,
            started_at=now,
            finished_at=now if status != StepStatus.PAUSED else None,
            input_payload=input_payload,
            output_payload=output_payload,
            error_payload=error_payload,
        )
        self.session.add(row)
        await self.session.flush()

    async def _record_transition(
        self,
        *,
        run_id: str,
        edge: dict[str, Any],
        from_node_id: str,
        to_node_id: str,
        reason: str,
    ) -> None:
        row = PipelineTransitionHistoryModel(
            id=_uuid(),
            pipeline_run_id=run_id,
            edge_id=str(edge.get("id")) if edge.get("id") else None,
            from_node_id=from_node_id,
            to_node_id=to_node_id,
            reason=reason,
        )
        self.session.add(row)
        await self.session.flush()

    def _pick_transition(
        self,
        edges: list[dict[str, Any]],
        preferred: list[str],
    ) -> dict[str, Any] | None:
        for transition in preferred:
            matching = [
                edge
                for edge in edges
                if str(edge.get("transition_type", "")) == transition
            ]
            if matching:
                return sorted(matching, key=lambda item: int(item.get("priority", 0) or 0))[0]
        return None

    def _node_type_to_step_type(self, node_type: str) -> StepType:
        mapping = {
            "agent": StepType.AGENT_STEP,
            "approval": StepType.APPROVAL_GATE,
            "condition": StepType.CONDITION,
            "end": StepType.TERMINAL,
        }
        return mapping.get(node_type, StepType.AGENT_STEP)

    def _evaluate_condition(
        self,
        *,
        node_config: dict[str, Any],
        run: RunModel,
        step_outputs: dict[str, dict[str, Any]],
        step_statuses: dict[str, str],
        previous_node_id: str | None = None,
    ) -> bool:
        field = str(node_config.get("field", "")).strip()
        operator = str(node_config.get("operator", "==")).strip()
        expected = node_config.get("value")

        previous_output: dict[str, Any] = {}
        previous_status: str | None = None
        if previous_node_id:
            previous_output = step_outputs.get(previous_node_id) or {}
            previous_status = step_statuses.get(previous_node_id)
        elif step_outputs:
            latest_node_id = next(reversed(step_outputs))
            previous_output = step_outputs.get(latest_node_id) or {}
            previous_status = step_statuses.get(latest_node_id)

        context: dict[str, Any] = {
            "run": {
                "status": str(run.status),
                "retry_count": int(run.retry_count or 0),
            },
            "step": {
                "output": previous_output,
                "status": previous_status,
            },
            "output": previous_output,
            "steps": {
                "outputs": step_outputs,
                "statuses": step_statuses,
            },
        }
        actual = self._resolve_condition_field(context, field)
        return self._compare_condition(actual, operator, expected)

    def _resolve_condition_field(self, context: dict[str, Any], field: str) -> Any:
        if not field:
            return None
        current: Any = context
        for part in field.split("."):
            if isinstance(current, dict) and part in current:
                current = current[part]
                continue
            return None
        return current

    def _compare_condition(self, actual: Any, operator: str, expected: Any) -> bool:
        if operator == "exists":
            return actual is not None
        if operator == "not_exists":
            return actual is None

        if operator in {">", ">=", "<", "<="}:
            try:
                left = float(actual)
                right = float(expected)
            except (TypeError, ValueError):
                return False
            if operator == ">":
                return left > right
            if operator == ">=":
                return left >= right
            if operator == "<":
                return left < right
            return left <= right

        if operator in ("contains", "not_contains"):
            search_str = str(expected)
            if isinstance(actual, str):
                found = search_str in actual
            elif isinstance(actual, dict):
                # Search in stringified dict (handles nested content)
                found = search_str in str(actual)
            elif isinstance(actual, list):
                found = expected in actual
            else:
                found = False
            return found if operator == "contains" else not found

        left = self._coerce_condition_value(actual)
        right = self._coerce_condition_value(expected)

        if operator == "!=":
            return left != right

        return left == right

    def _coerce_condition_value(self, value: Any) -> Any:
        if isinstance(value, str):
            raw = value.strip()
            lowered = raw.lower()
            if lowered == "true":
                return True
            if lowered == "false":
                return False
            if lowered in {"none", "null"}:
                return None
            if re.fullmatch(r"-?\d+", raw):
                try:
                    return int(raw)
                except ValueError:
                    return raw
            if re.fullmatch(r"-?\d+\.\d+", raw):
                try:
                    return float(raw)
                except ValueError:
                    return raw
            return raw
        return value

    def _extract_agent_output_payload(self, content: str) -> dict[str, Any]:
        payload: dict[str, Any] = {"content": content}
        text = (content or "").strip()
        if not text:
            return payload

        parsed = self._parse_json_object(text)
        if isinstance(parsed, dict):
            payload.update(parsed)
            return payload

        flag_match = re.search(r"tests_passed\s*[:=]\s*(true|false)", text, re.IGNORECASE)
        if flag_match:
            payload["tests_passed"] = flag_match.group(1).lower() == "true"

        comment_match = re.search(r"comment\s*[:=]\s*(.+)", text, re.IGNORECASE)
        if comment_match:
            payload["comment"] = comment_match.group(1).strip()

        return payload

    def _validate_governance_step_output(
        self,
        *,
        agent: AgentSchema,
        step_model: StepModel,
        step_output: dict[str, Any],
        llm_content: str,
    ) -> None:
        if not self._is_governance_agent(agent):
            return

        envelope = self._extract_governance_envelope(step_output, llm_content)
        if envelope is None:
            raise ExecutionError(
                f"Governance agent '{step_model.agent_name}' must return strict JSON envelope "
                "agent_result_v1. Plain text responses are not allowed."
            )

        missing_keys = [
            key
            for key in ("version", "agent_role", "status", "summary", "result", "decision", "actions")
            if key not in envelope
        ]
        if missing_keys:
            raise ExecutionError(
                f"Governance agent '{step_model.agent_name}' returned invalid agent_result_v1: "
                f"missing keys: {', '.join(missing_keys)}"
            )

        if envelope.get("version") != "agent_result_v1":
            raise ExecutionError(
                f"Governance agent '{step_model.agent_name}' must set version='agent_result_v1'"
            )

        status = str(envelope.get("status", "")).strip().lower()
        if status not in {"success", "blocked", "needs_retry", "failed", "handoff"}:
            raise ExecutionError(
                f"Governance agent '{step_model.agent_name}' returned unsupported status '{status}'"
            )

        decision = envelope.get("decision")
        if not isinstance(decision, dict) or not str(decision.get("type", "")).strip():
            raise ExecutionError(
                f"Governance agent '{step_model.agent_name}' must include decision.type in agent_result_v1"
            )

        actions = envelope.get("actions")
        if not isinstance(actions, list):
            raise ExecutionError(
                f"Governance agent '{step_model.agent_name}' must return actions as an array"
            )
        if actions:
            raise ExecutionError(
                f"Governance agent '{step_model.agent_name}' is not allowed to execute actions; actions must be empty"
            )

        result = envelope.get("result")
        if not isinstance(result, dict):
            raise ExecutionError(
                f"Governance agent '{step_model.agent_name}' must return result as an object"
            )

        if not str(envelope.get("summary", "")).strip():
            raise ExecutionError(
                f"Governance agent '{step_model.agent_name}' must provide a non-empty summary"
            )

        if self._normalize_governance_label(step_model.agent_name) == "business architect":
            target = decision.get("target") if isinstance(decision, dict) else None
            target_agent = ""
            target_key = ""
            if isinstance(target, dict):
                target_agent = str(target.get("agent", "")).strip()
                target_key = str(target.get("agent_key", "")).strip()
            resolved_target = self._resolve_configured_agent_name(
                run=None,
                raw_ref=target_agent,
                raw_key=target_key,
                step_model=step_model,
            )
            if self._normalize_governance_label(resolved_target) != "tech lead":
                raise ExecutionError(
                    "Business Architect must hand off to Tech Lead in decision.target.agent_key"
                )

    async def _apply_governance_step_outcome(
        self,
        *,
        run: RunModel,
        step_model: StepModel,
        agents: dict[str, AgentSchema],
        emitter: EventEmitter,
    ) -> str | None:
        output_data = step_model.output_data if isinstance(step_model.output_data, dict) else {}
        llm_content = str(output_data.get("content", ""))
        envelope = self._extract_governance_envelope(output_data, llm_content)
        if envelope is None:
            return None

        self._update_run_display_title_from_governance(run, envelope)

        normalized_agent = self._normalize_governance_label(step_model.agent_name)
        decision = envelope.get("decision") if isinstance(envelope.get("decision"), dict) else {}
        decision_type = str(decision.get("type", "")).strip().lower()
        status = str(envelope.get("status", "")).strip().lower()

        if status in {"blocked", "needs_retry"} or decision_type in {"blocked", "needs_retry"}:
            await self._pause_run_for_governance_clarification(
                run=run,
                step_model=step_model,
                envelope=envelope,
                emitter=emitter,
            )
            return "paused"

        if normalized_agent == "business architect":
            await self._hydrate_next_tech_lead_step(run=run, envelope=envelope)
            return None

        if normalized_agent != "tech lead":
            self._clear_governance_clarification_state(run)
            return None

        await self._apply_tech_lead_handoff(
            run=run,
            step_model=step_model,
            envelope=envelope,
            agents=agents,
            emitter=emitter,
        )
        return "paused" if run.status in {RunStatus.PAUSED, RunStatus.NEEDS_CLARIFICATION} else None

    async def _apply_execution_step_outcome(
        self,
        *,
        run: RunModel,
        step_model: StepModel,
        agents: dict[str, AgentSchema],
        emitter: EventEmitter,
    ) -> str | None:
        if self._normalize_governance_label(step_model.agent_name) in self.GOVERNANCE_AGENT_NAMES:
            return None
        if not self._step_requires_implementation_output(run=run, step_model=step_model):
            return None

        output_data = step_model.output_data if isinstance(step_model.output_data, dict) else {}
        llm_content = str(output_data.get("content", ""))
        envelope = self._extract_governance_envelope(output_data, llm_content)
        if envelope is None:
            return None

        decision = envelope.get("decision") if isinstance(envelope.get("decision"), dict) else {}
        decision_type = str(decision.get("type", "")).strip().lower()
        if decision_type not in {"handoff", "complete_step"}:
            return None

        if await self._has_future_steps(run_id=run.id, current_order=step_model.order):
            return None

        target = decision.get("target") if isinstance(decision.get("target"), dict) else {}
        handoff_instruction = str(target.get("instruction", "")).strip()
        if not target or not handoff_instruction:
            return None

        agent_name = self._resolve_execution_handoff_agent(
            run=run,
            step_model=step_model,
            target=target,
        )
        if not agent_name or agent_name not in agents:
            blocking_reason = (
                "Execution step returned unresolved handoff target. "
                f"Requested target: {str(target.get('agent_key') or target.get('agent') or '').strip() or '<empty>'}."
            )
            run.status = RunStatus.PAUSED
            run.blocked_reason = blocking_reason
            emitter.emit(
                EventType.RUN_STATUS_CHANGED,
                run_id=run.id,
                payload={"status": "paused", "blocked_reason": blocking_reason},
            )
            return "paused"

        await self._append_linear_step(
            run=run,
            step_def={
                "agent_name": agent_name,
                "title": str(target.get("title") or "Execution").strip() or "Execution",
                "instruction": handoff_instruction,
                "input_data": {
                    "phase": "execution",
                    "source_task": "",
                    "execution_plan_step": True,
                    "handoff_from_step_id": step_model.id,
                    **self._build_run_execution_context(run),
                },
            },
            order=step_model.order + 1,
        )
        return None

    async def _apply_validation_step_outcome(
        self,
        *,
        run: RunModel,
        step_model: StepModel,
        agents: dict[str, AgentSchema],
        emitter: EventEmitter,
    ) -> str | None:
        if self._normalize_governance_label(step_model.agent_name) in self.GOVERNANCE_AGENT_NAMES:
            return None
        if self._step_requires_implementation_output(run=run, step_model=step_model):
            return None

        validation_kind = self._classify_execution_agent_kind(step_model.agent_name)
        if validation_kind not in {"qa", "review"}:
            return None

        output_data = step_model.output_data if isinstance(step_model.output_data, dict) else {}
        llm_content = str(output_data.get("content", ""))
        envelope = self._extract_governance_envelope(output_data, llm_content) or output_data
        outcome = self._derive_validation_outcome(envelope)

        if outcome == "pass":
            return None

        if outcome == "blocked":
            blocking_reason = self._derive_validation_blocked_reason(envelope)
            run.status = RunStatus.NEEDS_CLARIFICATION
            run.blocked_reason = blocking_reason[:2000]
            emitter.emit(
                EventType.RUN_STATUS_CHANGED,
                run_id=run.id,
                payload={"status": RunStatus.NEEDS_CLARIFICATION.value, "blocked_reason": run.blocked_reason},
            )
            return "paused"

        if self._allows_validation_only_terminal_outcome(run=run):
            return None

        target = {}
        decision = envelope.get("decision") if isinstance(envelope.get("decision"), dict) else {}
        if isinstance(decision.get("target"), dict):
            target = decision["target"]

        agent_name = self._resolve_validation_handoff_agent(
            run=run,
            step_model=step_model,
            target=target,
        )
        if not agent_name:
            agent_name = await self._find_previous_implementation_agent_name(
                run_id=run.id,
                current_order=step_model.order,
            )
        if not agent_name or agent_name not in agents:
            blocking_reason = (
                "Validation step failed but did not provide a resolvable implementation agent for fixes. "
                f"Requested target: {str(target.get('agent_key') or target.get('agent') or '').strip() or '<empty>'}."
            )
            run.status = RunStatus.PAUSED
            run.blocked_reason = blocking_reason[:2000]
            emitter.emit(
                EventType.RUN_STATUS_CHANGED,
                run_id=run.id,
                payload={"status": "paused", "blocked_reason": run.blocked_reason},
            )
            return "paused"

        await self._replace_future_linear_steps(
            run=run,
            current_order=step_model.order,
            step_defs=self._build_validation_retry_step_defs(
                run=run,
                step_model=step_model,
                agent_name=agent_name,
                target=target,
                envelope=envelope,
            ),
        )
        return None

    async def _hydrate_next_tech_lead_step(self, *, run: RunModel, envelope: dict[str, Any]) -> None:
        stmt = (
            select(StepModel)
            .where(
                StepModel.run_id == run.id,
                StepModel.status == StepStatus.PENDING,
                StepModel.agent_name == "Tech Lead",
            )
            .order_by(StepModel.order.asc())
            .limit(1)
        )
        next_step = (await self.session.execute(stmt)).scalar_one_or_none()
        if not next_step:
            return
        input_data = next_step.input_data if isinstance(next_step.input_data, dict) else {}
        input_data["business_analysis"] = envelope
        next_step.input_data = input_data

    async def _apply_tech_lead_handoff(
        self,
        *,
        run: RunModel,
        step_model: StepModel,
        envelope: dict[str, Any],
        agents: dict[str, AgentSchema],
        emitter: EventEmitter,
    ) -> None:
        decision = envelope.get("decision") if isinstance(envelope.get("decision"), dict) else {}
        target = decision.get("target") if isinstance(decision.get("target"), dict) else {}
        mode = str(target.get("mode", "")).strip().lower() or "single_agent"
        requested_agent = ""
        if isinstance(run.config, dict):
            pre_analysis = run.config.get("pre_analysis")
            if isinstance(pre_analysis, dict):
                requested_agent = str(
                    pre_analysis.get("requested_agent") or pre_analysis.get("selected_execution_agent") or ""
                ).strip()

        step_defs = self._extract_execution_step_definitions(
            run=run,
            envelope=envelope,
            fallback_agent=requested_agent,
        )
        if mode == "pipeline" and len(step_defs) < 2:
            await self._pause_run_for_governance_clarification(
                run=run,
                step_model=step_model,
                envelope=envelope,
                emitter=emitter,
                blocking_reason=(
                    "Tech Lead определил, что нужен pipeline, но не вернул валидный execution_plan. "
                    "Нужно заново выбрать исполнителей и сформировать корректный план."
                ),
            )
            return

        if not step_defs:
            await self._pause_run_for_governance_clarification(
                run=run,
                step_model=step_model,
                envelope=envelope,
                emitter=emitter,
                blocking_reason="Tech Lead не вернул исполнителя или валидный план выполнения.",
            )
            return

        invalid_agents = [
            step_def["agent_name"]
            for step_def in step_defs
            if step_def["agent_name"] not in agents or self._normalize_governance_label(step_def["agent_name"]) in self.GOVERNANCE_AGENT_NAMES
        ]
        if invalid_agents:
            available_agents = sorted(
                agent.name
                for agent in agents.values()
                if self._normalize_governance_label(agent.name) not in self.GOVERNANCE_AGENT_NAMES
            )
            await self._pause_run_for_governance_clarification(
                run=run,
                step_model=step_model,
                envelope=envelope,
                emitter=emitter,
                blocking_reason=(
                    "Tech Lead выбрал недоступных исполнителей: "
                    + ", ".join(sorted(set(invalid_agents)))
                    + (
                        ". Доступные исполнители: " + ", ".join(available_agents)
                        if available_agents
                        else ""
                    )
                ),
            )
            return

        invalid_plan_reason = self._derive_invalid_execution_plan_reason(
            run=run,
            step_defs=step_defs,
            requested_agent=requested_agent,
        )
        if invalid_plan_reason:
            await self._pause_run_for_governance_clarification(
                run=run,
                step_model=step_model,
                envelope=envelope,
                emitter=emitter,
                blocking_reason=invalid_plan_reason,
            )
            return

        if isinstance(run.config, dict):
            config = run.config
            pre_analysis = config.get("pre_analysis")
            if isinstance(pre_analysis, dict) and step_defs:
                pre_analysis["selected_execution_agent"] = step_defs[0]["agent_name"]
                config["pre_analysis"] = pre_analysis
            run.config = {**config}
        self._clear_governance_clarification_state(run)

        await self._replace_future_linear_steps(
            run=run,
            current_order=step_model.order,
            step_defs=step_defs,
        )

    async def _pause_run_for_governance_clarification(
        self,
        *,
        run: RunModel,
        step_model: StepModel,
        envelope: dict[str, Any],
        emitter: EventEmitter,
        blocking_reason: str | None = None,
    ) -> None:
        blocking_reason = blocking_reason or self._derive_governance_blocking_reason(envelope)
        self._store_governance_clarification_state(
            run=run,
            step_model=step_model,
            envelope=envelope,
            blocking_reason=blocking_reason,
        )
        follow_up_steps = self._build_governance_followup_steps(run=run, step_model=step_model)
        await self._replace_future_linear_steps(
            run=run,
            current_order=step_model.order,
            step_defs=follow_up_steps,
        )
        run.status = RunStatus.NEEDS_CLARIFICATION
        run.blocked_reason = blocking_reason[:2000]
        emitter.emit(
            EventType.RUN_STATUS_CHANGED,
            run_id=run.id,
            payload={"status": RunStatus.NEEDS_CLARIFICATION.value, "blocked_reason": run.blocked_reason},
        )

    def _build_governance_followup_steps(
        self,
        *,
        run: RunModel,
        step_model: StepModel,
    ) -> list[dict[str, Any]]:
        agent_name = step_model.agent_name
        context = self._build_run_execution_context(run)
        followup_instruction = (
            "Пользователь должен дать уточнение. После комментария пересобери анализ и верни "
            "обновлённый agent_result_v1 без prose."
        )
        step_defs: list[dict[str, Any]] = [
            {
                "agent_name": agent_name,
                "title": f"{step_model.title or 'Analysis'} · Clarification",
                "instruction": followup_instruction,
                "input_data": {
                    "phase": "pre_analysis",
                    "source_task": run.user_task,
                    "required_contract": "agent_result_v1",
                    "resume_reason": "clarification_requested",
                    **context,
                },
            }
        ]
        normalized_agent = self._normalize_governance_label(agent_name)
        if normalized_agent == "business architect":
            step_defs.append(
                {
                    "agent_name": "Tech Lead",
                    "title": "Technical Analysis",
                    "instruction": _compact_governance_instruction("tech_lead"),
                    "input_data": {
                        "phase": "pre_analysis",
                        "source_task": run.user_task,
                        "required_contract": "agent_result_v1",
                        **context,
                    },
                }
            )
        return step_defs

    async def _replace_future_linear_steps(
        self,
        *,
        run: RunModel,
        current_order: int,
        step_defs: list[dict[str, Any]],
    ) -> None:
        stmt = (
            select(StepModel)
            .where(StepModel.run_id == run.id, StepModel.order > current_order)
            .order_by(StepModel.order.asc())
        )
        existing = (await self.session.execute(stmt)).scalars().all()
        for step in existing:
            await self.session.delete(step)
        await self.session.flush()

        next_order = current_order + 1
        for step_def in step_defs:
            self.session.add(
                StepModel(
                    id=_uuid(),
                    run_id=run.id,
                    agent_name=str(step_def["agent_name"]),
                    instruction=str(step_def["instruction"]),
                    title=str(step_def.get("title", "")),
                    order=next_order,
                    status=StepStatus.PENDING,
                    input_data=step_def.get("input_data") if isinstance(step_def.get("input_data"), dict) else {},
                )
            )
            next_order += 1
        await self.session.flush()

    async def _append_linear_step(
        self,
        *,
        run: RunModel,
        step_def: dict[str, Any],
        order: int,
    ) -> None:
        stmt = select(StepModel).where(StepModel.run_id == run.id, StepModel.order >= order).order_by(StepModel.order.desc())
        existing = (await self.session.execute(stmt)).scalars().all()
        for step in existing:
            step.order = int(step.order) + 1

        self.session.add(
            StepModel(
                id=_uuid(),
                run_id=run.id,
                agent_name=str(step_def["agent_name"]),
                instruction=str(step_def["instruction"]),
                title=str(step_def.get("title", "")),
                order=order,
                status=StepStatus.PENDING,
                input_data=step_def.get("input_data") if isinstance(step_def.get("input_data"), dict) else {},
            )
        )
        await self.session.flush()

    async def _has_future_steps(self, *, run_id: str, current_order: int) -> bool:
        stmt = select(StepModel).where(StepModel.run_id == run_id, StepModel.order > current_order).limit(1)
        return (await self.session.execute(stmt)).scalar_one_or_none() is not None

    def _extract_execution_step_definitions(
        self,
        *,
        run: RunModel,
        envelope: dict[str, Any],
        fallback_agent: str,
    ) -> list[dict[str, Any]]:
        runtime_context = self._build_run_execution_context(run)
        result = envelope.get("result") if isinstance(envelope.get("result"), dict) else {}
        execution_plan = None
        for key in ("execution_plan", "plan", "pipeline", "steps"):
            candidate = result.get(key)
            if isinstance(candidate, list):
                execution_plan = candidate
                break

        step_defs: list[dict[str, Any]] = []
        if execution_plan:
            for item in execution_plan:
                if not isinstance(item, dict):
                    continue
                agent_name = self._resolve_configured_agent_name(
                    run=run,
                    raw_ref=str(item.get("agent") or item.get("agent_name") or "").strip(),
                    raw_key=str(item.get("agent_key") or "").strip(),
                )
                instruction = str(item.get("instruction") or "").strip()
                if not agent_name or not instruction:
                    continue
                step_defs.append(
                    {
                        "agent_name": agent_name,
                        "title": str(item.get("title") or item.get("name") or "Execution").strip() or "Execution",
                        "instruction": instruction,
                        "input_data": {
                            "phase": "execution",
                            "source_task": run.user_task,
                            "execution_plan_step": True,
                            **runtime_context,
                        },
                    }
                )

        if step_defs:
            return step_defs

        target = envelope.get("decision") if isinstance(envelope.get("decision"), dict) else {}
        target_meta = target.get("target") if isinstance(target.get("target"), dict) else {}
        agent_name = self._resolve_configured_agent_name(
            run=run,
            raw_ref=str(target_meta.get("agent") or fallback_agent or "").strip(),
            raw_key=str(target_meta.get("agent_key") or "").strip(),
        )
        if not agent_name:
            return []
        return [
            {
                "agent_name": agent_name,
                "title": "Execution",
                "instruction": self._build_execution_instruction_from_governance(envelope),
                "input_data": {
                    "phase": "execution",
                    "source_task": run.user_task,
                    "pre_analysis_required": True,
                    **runtime_context,
                },
            }
        ]

    def _build_execution_instruction_from_governance(self, envelope: dict[str, Any]) -> str:
        result = envelope.get("result") if isinstance(envelope.get("result"), dict) else {}
        decision = envelope.get("decision") if isinstance(envelope.get("decision"), dict) else {}
        target = decision.get("target") if isinstance(decision.get("target"), dict) else {}

        sections: list[str] = ["Выполни согласованный handoff от Tech Lead."]
        summary = str(envelope.get("summary", "")).strip()
        if summary:
            sections.append(f"Краткая цель: {summary}")
        scope = str(result.get("scope", "")).strip()
        if scope:
            sections.append(f"Область: {scope}")
        reason = str(target.get("reason", "")).strip()
        if reason:
            sections.append(f"Контекст handoff: {reason}")

        acceptance = result.get("acceptance_criteria")
        if isinstance(acceptance, list):
            cleaned = [str(item).strip() for item in acceptance if str(item).strip()]
            if cleaned:
                sections.append("Критерии готовности:\n- " + "\n- ".join(cleaned[:8]))

        constraints = result.get("constraints")
        if isinstance(constraints, list):
            cleaned = [str(item).strip() for item in constraints if str(item).strip()]
            if cleaned:
                sections.append("Ограничения:\n- " + "\n- ".join(cleaned[:6]))

        return "\n\n".join(section for section in sections if section).strip()

    def _resolve_execution_handoff_agent(
        self,
        *,
        run: RunModel,
        step_model: StepModel,
        target: dict[str, Any],
    ) -> str:
        raw_ref = str(target.get("agent") or "").strip()
        raw_key = str(target.get("agent_key") or "").strip()
        resolved = self._resolve_configured_agent_name(
            run=run,
            raw_ref=raw_ref,
            raw_key=raw_key,
        )
        if resolved and resolved != raw_ref:
            return resolved
        if resolved and any(
            item.get("name") == resolved
            for item in (run.config.get("available_execution_agents", []) if isinstance(run.config, dict) else [])
            if isinstance(item, dict)
        ):
            return resolved

        normalized_ref = self._normalize_governance_label(raw_ref)
        if (
            self._classify_execution_agent_kind(step_model.agent_name) == "implementation"
            and normalized_ref in {"developer", "backend developer", "frontend developer", "engineer", "executor"}
        ):
            return step_model.agent_name
        return resolved

    def _derive_invalid_execution_plan_reason(
        self,
        *,
        run: RunModel,
        step_defs: list[dict[str, Any]],
        requested_agent: str,
    ) -> str | None:
        if not step_defs:
            return None

        kinds = [self._classify_planned_step_kind(step_def) for step_def in step_defs]
        implementation_indices = [index for index, kind in enumerate(kinds) if kind == "implementation"]
        first_implementation_index = implementation_indices[0] if implementation_indices else None
        requires_implementation = self._task_requires_implementation(run=run, requested_agent=requested_agent)

        if requires_implementation and first_implementation_index is None:
            selected_agents = ", ".join(
                str(step_def.get("agent_name", "")).strip() for step_def in step_defs if step_def.get("agent_name")
            )
            return (
                "Tech Lead вернул план без шага реализации. "
                f"Для этой задачи требуется исполнитель-разработчик, но в плане указаны: {selected_agents}."
            )

        if first_implementation_index is not None:
            invalid_prefix_agents = [
                str(step_defs[index].get("agent_name", "")).strip()
                for index, kind in enumerate(kinds)
                if kind in {"review", "qa"} and index < first_implementation_index
            ]
            if invalid_prefix_agents:
                return (
                    "Tech Lead разместил review/QA шаг до реализации. "
                    "Сначала должен идти шаг внедрения, затем проверка. "
                    f"Некорректные шаги до реализации: {', '.join(invalid_prefix_agents)}."
                )

        return None

    def _classify_planned_step_kind(self, step_def: dict[str, Any]) -> str:
        agent_name = str(step_def.get("agent_name", "")).strip()
        agent_kind = self._classify_execution_agent_kind(agent_name)
        if agent_kind in {"review", "qa"}:
            return agent_kind

        planned_scope = " ".join(
            filter(
                None,
                [
                    str(step_def.get("title", "")).strip(),
                    str(step_def.get("instruction", "")).strip(),
                ],
            )
        ).lower()
        implementation_markers = ("реализ", "implement", "внедр", "build", "созд", "доработ", "исправ")
        architecture_markers = ("архитект", "design", "blueprint", "проектирован")

        if any(marker in planned_scope for marker in architecture_markers) and not any(
            marker in planned_scope for marker in implementation_markers
        ):
            return "architecture"
        if any(marker in planned_scope for marker in implementation_markers):
            return "implementation"

        return agent_kind

    def _task_requires_implementation(self, *, run: RunModel, requested_agent: str) -> bool:
        config = run.config if isinstance(run.config, dict) else {}
        if bool(config.get("allow_validation_without_implementation")):
            return False

        task_text = str(getattr(run, "user_task", "") or "")
        task_intent = str(config.get("task_intent") or classify_task_intent(task_text)).strip().lower()
        if task_intent in {"review", "qa"}:
            return False
        if task_intent == "mixed":
            return True

        implementation_markers = (
            "реализ",
            "внедр",
            "доработ",
            "исправ",
            "integrat",
            "implement",
            "build",
            "create",
            "добав",
        )
        if any(marker in task_text.strip().lower() for marker in implementation_markers):
            return True

        return self._classify_execution_agent_kind(requested_agent) == "implementation"

    def _classify_execution_agent_kind(self, agent_name: str) -> str:
        normalized = self._normalize_governance_label(agent_name)
        if any(marker in normalized for marker in ("review", "reviewer")):
            return "review"
        if any(marker in normalized for marker in ("qa", "test", "tester")):
            return "qa"
        if any(marker in normalized for marker in ("developer", "engineer", "frontend", "backend", "fullstack", "implement")):
            return "implementation"
        if "architect" in normalized or "architector" in normalized:
            return "architecture"
        return "general"

    def _derive_validation_outcome(self, envelope: dict[str, Any]) -> str:
        status = str(envelope.get("status", "")).strip().lower()
        if status in {"blocked", "needs_retry"}:
            return "blocked"

        result = envelope.get("result") if isinstance(envelope.get("result"), dict) else {}
        verdict = str(result.get("verdict", "")).strip().lower()
        if verdict in {"approve", "approve_with_comments", "pass"}:
            return "pass"
        if verdict in {"request_changes", "fail"}:
            return "fail"
        if verdict in {"need_more_context", "blocked"}:
            return "blocked"

        if envelope.get("tests_passed") is True:
            return "pass"
        if envelope.get("tests_passed") is False:
            return "fail"
        if result.get("tests_passed") is True:
            return "pass"
        if result.get("tests_passed") is False:
            return "fail"

        failed_checks = result.get("failed_checks")
        blocking_issues = result.get("blocking_issues")
        if isinstance(failed_checks, list) and failed_checks:
            return "fail"
        if isinstance(blocking_issues, list) and blocking_issues:
            return "fail"

        summary = str(envelope.get("summary", "")).strip().lower()
        if any(marker in summary for marker in ("неполная реализац", "request changes", "changes requested")):
            return "fail"

        return "pass"

    def _derive_validation_blocked_reason(self, envelope: dict[str, Any]) -> str:
        decision = envelope.get("decision") if isinstance(envelope.get("decision"), dict) else {}
        target = decision.get("target") if isinstance(decision.get("target"), dict) else {}
        reason = str(target.get("reason", "")).strip()
        if reason:
            return reason

        result = envelope.get("result") if isinstance(envelope.get("result"), dict) else {}
        context_gaps = result.get("context_gaps")
        if isinstance(context_gaps, list):
            cleaned = [str(item).strip() for item in context_gaps if str(item).strip()]
            if cleaned:
                return "Недостаточно данных для validation-step: " + "; ".join(cleaned[:5])

        open_questions = result.get("open_questions")
        if isinstance(open_questions, list):
            cleaned = [str(item).strip() for item in open_questions if str(item).strip()]
            if cleaned:
                return "Недостаточно данных для validation-step: " + "; ".join(cleaned[:5])

        summary = str(envelope.get("summary", "")).strip()
        if summary:
            return summary
        return "Validation step is blocked by missing context"

    async def _find_previous_implementation_agent_name(self, *, run_id: str, current_order: int) -> str | None:
        stmt = (
            select(StepModel)
            .where(StepModel.run_id == run_id, StepModel.order < current_order)
            .order_by(StepModel.order.desc())
        )
        previous_steps = (await self.session.execute(stmt)).scalars().all()
        for step in previous_steps:
            if self._classify_execution_agent_kind(step.agent_name) == "implementation":
                return step.agent_name
        return None

    def _build_validation_retry_step_defs(
        self,
        *,
        run: RunModel,
        step_model: StepModel,
        agent_name: str,
        target: dict[str, Any],
        envelope: dict[str, Any],
    ) -> list[dict[str, Any]]:
        fix_instruction = str(target.get("instruction", "")).strip() or self._build_validation_fix_instruction(envelope)
        context = self._build_run_execution_context(run)
        retry_instruction = (
            "Повтори проверку после исправлений. Используй предыдущие findings и проверь, что замечания устранены."
        )
        return [
            {
                "agent_name": agent_name,
                "title": str(target.get("title") or "Rework").strip() or "Rework",
                "instruction": fix_instruction,
                "input_data": {
                    "phase": "execution",
                    "source_task": "",
                    "execution_plan_step": True,
                    "rework_requested_by_step_id": step_model.id,
                    **context,
                },
            },
            {
                "agent_name": step_model.agent_name,
                "title": str(step_model.title or "Validation").strip() or "Validation",
                "instruction": retry_instruction,
                "input_data": {
                    **(step_model.input_data if isinstance(step_model.input_data, dict) else {}),
                    "phase": "execution",
                    "validation_retry": True,
                    "retry_from_step_id": step_model.id,
                    **context,
                },
            },
        ]

    def _build_validation_fix_instruction(self, envelope: dict[str, Any]) -> str:
        result = envelope.get("result") if isinstance(envelope.get("result"), dict) else {}
        required_fixes = result.get("required_fixes")
        if isinstance(required_fixes, list):
            cleaned = [str(item).strip() for item in required_fixes if str(item).strip()]
            if cleaned:
                return "Исправь замечания QA/Code Review:\n- " + "\n- ".join(cleaned[:8])

        findings = result.get("findings")
        if isinstance(findings, list):
            proposals: list[str] = []
            for item in findings:
                if not isinstance(item, dict):
                    continue
                proposal = str(item.get("proposal", "")).strip()
                if proposal:
                    proposals.append(proposal)
            if proposals:
                return "Исправь замечания review:\n- " + "\n- ".join(proposals[:8])

        summary = str(envelope.get("summary", "")).strip()
        if summary:
            return f"Исправь замечания validation-step: {summary}"
        return "Исправь замечания validation-step и верни обновлённый результат."

    def _resolve_validation_handoff_agent(
        self,
        *,
        run: RunModel,
        step_model: StepModel,
        target: dict[str, Any],
    ) -> str | None:
        raw_ref = str(target.get("agent") or "").strip()
        raw_key = str(target.get("agent_key") or "").strip()
        resolved = self._resolve_configured_agent_name(run=run, raw_ref=raw_ref, raw_key=raw_key)
        if resolved and self._classify_execution_agent_kind(resolved) == "implementation":
            return resolved
        return None

    def _resolve_configured_agent_name(
        self,
        *,
        run: RunModel | None,
        raw_ref: str,
        raw_key: str,
        step_model: StepModel | None = None,
    ) -> str:
        ref = raw_ref.strip()
        key = raw_key.strip()
        normalized_key = self._normalize_agent_context_key(key)
        normalized_ref_key = self._normalize_agent_context_key(ref)
        config_sources: list[dict[str, Any]] = []
        run_config = getattr(run, "config", None)
        if isinstance(run_config, dict):
            for config_key in ("available_agents", "available_execution_agents"):
                candidate = run_config.get(config_key)
                if isinstance(candidate, list):
                    config_sources.extend(item for item in candidate if isinstance(item, dict))

        if not config_sources and step_model is not None:
            input_data = step_model.input_data if isinstance(step_model.input_data, dict) else {}
            for config_key in ("available_agents", "available_execution_agents"):
                candidate = input_data.get(config_key)
                if isinstance(candidate, list):
                    config_sources.extend(item for item in candidate if isinstance(item, dict))

        ref_normalized = self._normalize_governance_label(ref)
        for item in config_sources:
            item_key = str(item.get("key", "")).strip()
            item_key_normalized = self._normalize_agent_context_key(item_key)
            item_id = str(item.get("id", "")).strip()
            item_name = str(item.get("name", "")).strip()
            item_name_normalized = self._normalize_governance_label(item_name)
            if normalized_key and normalized_key == item_key_normalized:
                return item_name
            if normalized_ref_key and normalized_ref_key == item_key_normalized:
                return item_name
            if ref and ref == item_id:
                return item_name
            if ref and ref == item_name:
                return item_name
            if ref_normalized and ref_normalized == item_name_normalized:
                return item_name
        return ref

    def _normalize_agent_context_key(self, value: str) -> str:
        cleaned = re.sub(r"[^a-z0-9]+", "-", (value or "").strip().lower()).strip("-")
        return cleaned

    def _extract_governance_open_questions(self, envelope: dict[str, Any]) -> list[str]:
        result = envelope.get("result") if isinstance(envelope.get("result"), dict) else {}
        questions: list[str] = []
        for key in ("open_questions", "questions"):
            candidate = result.get(key)
            if isinstance(candidate, str) and candidate.strip():
                questions.append(candidate.strip())
            elif isinstance(candidate, list):
                questions.extend(
                    str(item).strip()
                    for item in candidate
                    if isinstance(item, str) and item.strip()
                )
        deduped: list[str] = []
        seen: set[str] = set()
        for question in questions:
            normalized = question.casefold()
            if normalized in seen:
                continue
            seen.add(normalized)
            deduped.append(question)
        return deduped[:10]

    def _derive_governance_blocking_reason(self, envelope: dict[str, Any]) -> str:
        result = envelope.get("result") if isinstance(envelope.get("result"), dict) else {}
        decision = envelope.get("decision") if isinstance(envelope.get("decision"), dict) else {}
        target = decision.get("target") if isinstance(decision.get("target"), dict) else {}
        for key in ("clarification_request", "missing_information", "questions"):
            candidate = result.get(key)
            if isinstance(candidate, str) and candidate.strip():
                return candidate.strip()
            if isinstance(candidate, list):
                items = [str(item).strip() for item in candidate if str(item).strip()]
                if items:
                    return "Нужно уточнение:\n- " + "\n- ".join(items[:8])
        reason = str(target.get("reason", "")).strip()
        if reason:
            return reason
        summary = str(envelope.get("summary", "")).strip()
        if summary:
            return summary
        return "Для продолжения запуска нужно уточнение пользователя."

    def _store_governance_clarification_state(
        self,
        *,
        run: RunModel,
        step_model: StepModel,
        envelope: dict[str, Any],
        blocking_reason: str,
    ) -> None:
        if not isinstance(run.config, dict):
            run.config = {}
        config = dict(run.config)
        config["clarification_questions"] = self._extract_governance_open_questions(envelope)
        config["clarification_requested_by"] = step_model.agent_name
        config["clarification_blocked_reason"] = blocking_reason[:2000]
        result = envelope.get("result") if isinstance(envelope.get("result"), dict) else {}
        diagnostics: list[str] = []
        for key in ("missing_information", "system_constraints", "diagnostics"):
            candidate = result.get(key)
            if isinstance(candidate, str) and candidate.strip():
                diagnostics.append(candidate.strip())
            elif isinstance(candidate, list):
                diagnostics.extend(
                    str(item).strip()
                    for item in candidate
                    if isinstance(item, str) and item.strip()
                )
        if diagnostics:
            deduped: list[str] = []
            seen: set[str] = set()
            for item in diagnostics:
                normalized = item.casefold()
                if normalized in seen:
                    continue
                seen.add(normalized)
                deduped.append(item)
            config["clarification_diagnostics"] = deduped[:10]
        run.config = config

    def _clear_governance_clarification_state(self, run: RunModel) -> None:
        if not isinstance(run.config, dict):
            return
        config = dict(run.config)
        changed = False
        for key in (
            "clarification_questions",
            "clarification_requested_by",
            "clarification_blocked_reason",
            "clarification_diagnostics",
        ):
            if key in config:
                config.pop(key, None)
                changed = True
        if changed:
            run.config = config

    def _update_run_display_title_from_governance(self, run: RunModel, envelope: dict[str, Any]) -> None:
        if not isinstance(run.config, dict):
            return
        result = envelope.get("result") if isinstance(envelope.get("result"), dict) else {}
        for key in ("run_title", "title", "task_title"):
            candidate = result.get(key)
            if isinstance(candidate, str) and candidate.strip():
                run.config = {**run.config, "display_title": candidate.strip()[:96]}
                return
        summary = str(envelope.get("summary", "")).strip()
        if summary:
            short_summary = summary[:96].rstrip()
            run.config = {**run.config, "display_title": short_summary}

    def _build_run_execution_context(self, run: RunModel) -> dict[str, Any]:
        if not isinstance(run.config, dict):
            return {}
        context: dict[str, Any] = {}
        for key in ("project_context", "input_files"):
            value = run.config.get(key)
            if value is not None:
                context[key] = value
        for key in ("available_agents", "available_execution_agents"):
            value = run.config.get(key)
            if value is not None:
                context[key] = value
        return context

    def _extract_governance_envelope(
        self,
        step_output: dict[str, Any],
        llm_content: str,
    ) -> dict[str, Any] | None:
        if self._is_governance_envelope(step_output):
            return step_output

        candidates: list[str] = []
        stripped = (llm_content or "").strip()
        if stripped:
            candidates.append(stripped)
        fenced_blocks = re.findall(r"```(?:json)?\s*([\s\S]*?)```", llm_content or "", flags=re.IGNORECASE)
        candidates.extend(block.strip() for block in fenced_blocks if block.strip())

        for candidate in candidates:
            parsed = self._parse_json_object(candidate)
            if self._is_governance_envelope(parsed):
                return parsed
        return None

    def _is_governance_envelope(self, payload: Any) -> bool:
        return (
            isinstance(payload, dict)
            and payload.get("version") == "agent_result_v1"
            and "decision" in payload
            and "actions" in payload
        )

    def _is_governance_agent(self, agent: AgentSchema) -> bool:
        labels = {
            self._normalize_governance_label(agent.name),
            self._normalize_governance_label(agent.role),
        }
        return any(label in self.GOVERNANCE_AGENT_NAMES for label in labels if label)

    def _normalize_governance_label(self, value: str | None) -> str:
        if not value:
            return ""
        return " ".join(value.strip().lower().split())

    def _parse_json_object(self, text: str) -> dict[str, Any] | None:
        candidate = text
        if "```" in text:
            block_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.IGNORECASE)
            if block_match:
                candidate = block_match.group(1).strip()
        try:
            data = json.loads(candidate)
        except Exception:
            return None
        if isinstance(data, dict):
            return data
        return None

    def _is_pull_request_step(self, instruction: str) -> bool:
        text = self._primary_instruction_text(instruction).lower()
        if not text:
            return False
        markers = (
            "pull request",
            "pull-request",
            "create pr",
            "open pr",
            "создай pull request",
            "создать pull request",
            "открой pull request",
            "создай pr",
            "создать pr",
        )
        return any(marker in text for marker in markers)

    def _primary_instruction_text(self, instruction: str) -> str:
        raw = (instruction or "").strip()
        if not raw:
            return ""
        marker = "Context only (do not treat this as mandatory acceptance criteria"
        if marker in raw:
            return raw.split(marker, 1)[0].strip()
        return raw

    def _has_tool_grant(self, agent: AgentSchema, permission: str) -> bool:
        grants = set(agent.tool_grants or [])
        return permission in grants

    async def _get_latest_github_connection(self) -> GitHubConnectionModel | None:
        result = await self.session.execute(
            select(GitHubConnectionModel).order_by(
                GitHubConnectionModel.updated_at.desc(),
                GitHubConnectionModel.created_at.desc(),
            )
        )
        return result.scalars().first()

    def _has_repo_scope(self, scope: str) -> bool:
        if not scope:
            return True
        scope_values = {item.strip().lower() for item in scope.replace(",", " ").split() if item.strip()}
        return bool({"repo", "public_repo"} & scope_values)

    def _extract_github_repo_ref(self, *texts: str) -> tuple[str, str] | None:
        patterns = (
            r"github\.com[:/](?P<owner>[A-Za-z0-9_.-]+)/(?P<repo>[A-Za-z0-9_.-]+)",
            r"https?://github\.com/(?P<owner>[A-Za-z0-9_.-]+)/(?P<repo>[A-Za-z0-9_.-]+)",
        )
        for text in texts:
            if not isinstance(text, str) or not text:
                continue
            for pattern in patterns:
                match = re.search(pattern, text)
                if not match:
                    continue
                owner = str(match.group("owner")).strip()
                repo = str(match.group("repo")).strip()
                if repo.endswith(".git"):
                    repo = repo[:-4]
                if owner and repo:
                    return owner, repo
        return None

    def _extract_github_pr_ref(self, *texts: str) -> tuple[str, str, int] | None:
        patterns = (
            r"github\.com[:/](?P<owner>[A-Za-z0-9_.-]+)/(?P<repo>[A-Za-z0-9_.-]+)/pull/(?P<number>\d+)",
            r"https?://github\.com/(?P<owner>[A-Za-z0-9_.-]+)/(?P<repo>[A-Za-z0-9_.-]+)/pull/(?P<number>\d+)",
        )
        for text in texts:
            if not isinstance(text, str) or not text:
                continue
            for pattern in patterns:
                match = re.search(pattern, text)
                if not match:
                    continue
                owner = str(match.group("owner")).strip()
                repo = str(match.group("repo")).strip()
                if repo.endswith(".git"):
                    repo = repo[:-4]
                try:
                    number = int(match.group("number"))
                except (TypeError, ValueError):
                    continue
                if owner and repo and number > 0:
                    return owner, repo, number
        return None

    def _extract_readme_content(self, llm_content: str, prior_outputs: list[str]) -> str | None:
        candidates = [llm_content, *reversed(prior_outputs)]
        for text in candidates:
            content = self._extract_markdown_from_text(text)
            if content:
                return content
        return None

    def _extract_markdown_from_text(self, text: str) -> str | None:
        raw = (text or "").strip()
        if not raw:
            return None

        parsed = self._parse_json_object(raw)
        if isinstance(parsed, dict):
            for key in ("readme_md", "readme_markdown", "readme", "markdown"):
                value = parsed.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()

        blocks = re.findall(r"```(?:markdown|md)?\s*([\s\S]*?)```", raw, flags=re.IGNORECASE)
        for block in blocks:
            candidate = block.strip()
            if candidate.startswith("#"):
                return candidate

        if raw.startswith("#"):
            return raw
        return None

    def _build_pr_title(self, run_task: str) -> str:
        task = (run_task or "").strip()
        if not task:
            return "Add README.md"
        short = task.splitlines()[0][:120].strip()
        return f"Add README.md: {short}" if short else "Add README.md"

    def _build_pr_body(self, llm_content: str) -> str:
        cleaned = (llm_content or "").strip()
        if not cleaned:
            return "Automated Pull Request created by Agent Orchestrator."
        if len(cleaned) > 6000:
            cleaned = f"{cleaned[:6000]}\n\n...[truncated]"
        return cleaned

    def _build_pr_branch_name(self, run_id: str, step_order: int) -> str:
        run_short = (run_id or "run").replace("-", "")[:12]
        return f"ao/{run_short}-step-{max(step_order, 0)}"

    async def _create_github_pr(
        self,
        *,
        connection: GitHubConnectionModel,
        owner: str,
        repo: str,
        branch_name: str,
        file_specs: list[dict[str, str]],
        pr_title: str,
        pr_body: str,
        base_branch: str | None = None,
        commit_message: str = "chore: update files via Agent Orchestrator",
        update_existing: bool = True,
    ) -> dict[str, Any]:
        headers = self._github_headers(connection)

        async with httpx.AsyncClient(timeout=30.0) as client:
            branch_created, resolved_base_branch = await self._ensure_github_branch(
                client=client,
                headers=headers,
                owner=owner,
                repo=repo,
                branch_name=branch_name,
                base_branch=base_branch,
            )
            committed_files = await self._commit_github_files(
                client=client,
                headers=headers,
                owner=owner,
                repo=repo,
                branch_name=branch_name,
                file_specs=file_specs,
                default_commit_message=commit_message,
            )

            pr_response = await client.post(
                f"https://api.github.com/repos/{owner}/{repo}/pulls",
                headers=headers,
                json={
                    "title": pr_title,
                    "head": branch_name,
                    "base": resolved_base_branch,
                    "body": pr_body,
                    "maintainer_can_modify": True,
                },
            )
            if pr_response.status_code == 201:
                pr_payload = self._ensure_github_success(pr_response)
                return {
                    "pr_created": True,
                    "pr_url": pr_payload.get("html_url", ""),
                    "pr_number": pr_payload.get("number"),
                    "branch_name": branch_name,
                    "repository": f"{owner}/{repo}",
                    "branch_created": branch_created,
                    "committed_files": committed_files,
                }

            if pr_response.status_code == 422:
                existing_pr = await self._find_existing_pull_request(
                    client=client,
                    headers=headers,
                    owner=owner,
                    repo=repo,
                    branch_name=branch_name,
                    base_branch=resolved_base_branch,
                )
                if existing_pr:
                    pr_number = existing_pr.get("number")
                    if update_existing and isinstance(pr_number, int):
                        patch_payload: dict[str, Any] = {}
                        if str(existing_pr.get("title", "") or "") != pr_title:
                            patch_payload["title"] = pr_title
                        if str(existing_pr.get("body", "") or "") != pr_body:
                            patch_payload["body"] = pr_body
                        if patch_payload:
                            update_response = await client.patch(
                                f"https://api.github.com/repos/{owner}/{repo}/pulls/{pr_number}",
                                headers=headers,
                                json=patch_payload,
                            )
                            existing_pr = self._ensure_github_success(update_response)
                    return {
                        "pr_created": True,
                        "pr_url": existing_pr.get("html_url", ""),
                        "pr_number": existing_pr.get("number"),
                        "branch_name": branch_name,
                        "repository": f"{owner}/{repo}",
                        "pr_reused": True,
                        "branch_created": branch_created,
                        "committed_files": committed_files,
                    }

            self._ensure_github_success(pr_response)
        raise ExecutionError("GitHub PR creation failed for unknown reason")

    async def _ensure_github_branch(
        self,
        *,
        client: httpx.AsyncClient,
        headers: dict[str, str],
        owner: str,
        repo: str,
        branch_name: str,
        base_branch: str | None,
    ) -> tuple[bool, str]:
        resolved_base_branch = base_branch or await self._get_github_default_branch(
            client=client,
            headers=headers,
            owner=owner,
            repo=repo,
        )
        base_sha = await self._get_github_branch_sha(
            client=client,
            headers=headers,
            owner=owner,
            repo=repo,
            branch_name=resolved_base_branch,
        )
        create_ref_response = await client.post(
            f"https://api.github.com/repos/{owner}/{repo}/git/refs",
            headers=headers,
            json={"ref": f"refs/heads/{branch_name}", "sha": base_sha},
        )
        if create_ref_response.status_code == 201:
            return True, resolved_base_branch
        if create_ref_response.status_code == 422:
            await self._get_github_branch_sha(
                client=client,
                headers=headers,
                owner=owner,
                repo=repo,
                branch_name=branch_name,
            )
            return False, resolved_base_branch
        self._ensure_github_success(create_ref_response)
        return False, resolved_base_branch

    async def _get_github_default_branch(
        self,
        *,
        client: httpx.AsyncClient,
        headers: dict[str, str],
        owner: str,
        repo: str,
    ) -> str:
        response = await client.get(
            f"https://api.github.com/repos/{owner}/{repo}",
            headers=headers,
        )
        payload = self._ensure_github_success(response)
        return str(payload.get("default_branch") or "main")

    async def _get_github_branch_sha(
        self,
        *,
        client: httpx.AsyncClient,
        headers: dict[str, str],
        owner: str,
        repo: str,
        branch_name: str,
    ) -> str:
        response = await client.get(
            f"https://api.github.com/repos/{owner}/{repo}/git/ref/{quote(f'heads/{branch_name}', safe='')}",
            headers=headers,
        )
        payload = self._ensure_github_success(response)
        sha = (payload.get("object") or {}).get("sha") if isinstance(payload.get("object"), dict) else None
        if not isinstance(sha, str) or not sha:
            raise ExecutionError("GitHub API returned empty base commit SHA for branch")
        return sha

    def _normalize_github_file_specs(self, *, action: dict[str, Any]) -> list[dict[str, str]]:
        raw_files = action.get("files")
        normalized: list[dict[str, str]] = []
        if isinstance(raw_files, list):
            for item in raw_files:
                if not isinstance(item, dict):
                    continue
                path = str(item.get("path", "") or "").strip()
                content = item.get("content")
                if not path or not isinstance(content, str):
                    continue
                spec = {"path": path, "content": content}
                message = str(item.get("message", "") or "").strip()
                if message:
                    spec["message"] = message
                normalized.append(spec)

        if normalized:
            return normalized

        path = str(action.get("path", "") or "").strip()
        content = action.get("content")
        if path and isinstance(content, str):
            spec = {"path": path, "content": content}
            message = str(action.get("message", "") or action.get("commit_message", "") or "").strip()
            if message:
                spec["message"] = message
            return [spec]
        return []

    async def _commit_github_files(
        self,
        *,
        client: httpx.AsyncClient,
        headers: dict[str, str],
        owner: str,
        repo: str,
        branch_name: str,
        file_specs: list[dict[str, str]],
        default_commit_message: str,
    ) -> list[dict[str, str]]:
        committed_files: list[dict[str, str]] = []
        for item in file_specs:
            path = str(item.get("path", "") or "").strip()
            content = str(item.get("content", ""))
            if not path:
                continue
            file_url = f"https://api.github.com/repos/{owner}/{repo}/contents/{quote(path, safe='')}"
            existing_sha: str | None = None
            operation = "created"
            existing_response = await client.get(
                file_url,
                headers=headers,
                params={"ref": branch_name},
            )
            if existing_response.status_code == 200:
                existing_payload = self._ensure_github_success(existing_response)
                raw_sha = existing_payload.get("sha")
                if isinstance(raw_sha, str) and raw_sha:
                    existing_sha = raw_sha
                    operation = "updated"
            elif existing_response.status_code != 404:
                self._ensure_github_success(existing_response)

            commit_payload: dict[str, Any] = {
                "message": str(item.get("message") or default_commit_message),
                "content": base64.b64encode(content.encode("utf-8")).decode("ascii"),
                "branch": branch_name,
            }
            if existing_sha:
                commit_payload["sha"] = existing_sha

            put_response = await client.put(
                file_url,
                headers=headers,
                json=commit_payload,
            )
            self._ensure_github_success(put_response)
            committed_files.append({"path": path, "operation": operation})
        return committed_files

    def _summarize_github_checks(
        self,
        *,
        status_payload: dict[str, Any],
        check_runs: list[dict[str, str]],
    ) -> str:
        status_state = str(status_payload.get("state", "") or "").lower()
        if status_state in {"failure", "error"}:
            return "failure"
        if status_state in {"pending"}:
            return "pending"

        has_pending = False
        for check in check_runs:
            status = str(check.get("status", "") or "").lower()
            conclusion = str(check.get("conclusion", "") or "").lower()
            if status != "completed":
                has_pending = True
                continue
            if conclusion in {"failure", "timed_out", "action_required", "cancelled", "startup_failure"}:
                return "failure"
            if conclusion in {"", "null"}:
                has_pending = True
        if has_pending:
            return "pending"
        if status_state == "success" or check_runs:
            return "success"
        return "unknown"

    async def _find_existing_pull_request(
        self,
        *,
        client: httpx.AsyncClient,
        headers: dict[str, str],
        owner: str,
        repo: str,
        branch_name: str,
        base_branch: str,
    ) -> dict[str, Any] | None:
        response = await client.get(
            f"https://api.github.com/repos/{owner}/{repo}/pulls",
            headers=headers,
            params={"state": "open", "head": f"{owner}:{branch_name}", "base": base_branch},
        )
        payload = self._ensure_github_success(response)
        if isinstance(payload, list) and payload:
            first = payload[0]
            if isinstance(first, dict):
                return first
        return None

    def _ensure_github_success(self, response: httpx.Response) -> Any:
        if response.status_code < 400:
            if response.status_code == 204:
                return {}
            if not response.content:
                return {}
            try:
                return response.json()
            except Exception:
                return {}
        try:
            payload = response.json()
        except Exception:
            payload = None
        message = None
        if isinstance(payload, dict):
            message = payload.get("message")
        if not message:
            message = response.text.strip() or "Unknown error"
        raise ExecutionError(f"GitHub API error ({response.status_code}): {message}")

    def _get_graph_runtime_current_node(self, run: RunModel) -> str | None:
        runtime = self._graph_runtime_payload(run)
        node_id = runtime.get("current_node_id")
        return str(node_id) if node_id else None

    def _set_graph_runtime_current_node(self, run: RunModel, node_id: str | None) -> None:
        config = dict(run.config or {})
        runtime_payload = self._graph_runtime_payload(run)
        runtime_payload["current_node_id"] = node_id
        config["__graph_runtime__"] = runtime_payload
        run.config = config  # type: ignore[assignment]

    def _get_graph_runtime_transition_count(self, run: RunModel) -> int:
        runtime = self._graph_runtime_payload(run)
        raw = runtime.get("transition_count", 0)
        try:
            return max(int(raw), 0)
        except (TypeError, ValueError):
            return 0

    def _set_graph_runtime_transition_count(self, run: RunModel, count: int) -> None:
        config = dict(run.config or {})
        runtime_payload = self._graph_runtime_payload(run)
        runtime_payload["transition_count"] = max(int(count), 0)
        config["__graph_runtime__"] = runtime_payload
        run.config = config  # type: ignore[assignment]

    def _get_graph_runtime_previous_node(self, run: RunModel) -> str | None:
        runtime = self._graph_runtime_payload(run)
        node_id = runtime.get("previous_node_id")
        return str(node_id) if node_id else None

    def _set_graph_runtime_previous_node(self, run: RunModel, node_id: str | None) -> None:
        config = dict(run.config or {})
        runtime_payload = self._graph_runtime_payload(run)
        runtime_payload["previous_node_id"] = node_id
        config["__graph_runtime__"] = runtime_payload
        run.config = config  # type: ignore[assignment]

    def _get_graph_runtime_condition_signatures(self, run: RunModel) -> dict[str, str]:
        runtime = self._graph_runtime_payload(run)
        value = runtime.get("condition_last_signature")
        if not isinstance(value, dict):
            return {}
        return {str(key): str(item) for key, item in value.items()}

    def _get_graph_runtime_condition_repeat_counts(self, run: RunModel) -> dict[str, int]:
        runtime = self._graph_runtime_payload(run)
        value = runtime.get("condition_repeat_count")
        if not isinstance(value, dict):
            return {}
        result: dict[str, int] = {}
        for key, item in value.items():
            try:
                result[str(key)] = int(item)
            except (TypeError, ValueError):
                continue
        return result

    def _set_graph_runtime_condition_state(
        self,
        run: RunModel,
        *,
        signatures: dict[str, str],
        repeat_counts: dict[str, int],
    ) -> None:
        config = dict(run.config or {})
        runtime_payload = self._graph_runtime_payload(run)
        runtime_payload["condition_last_signature"] = dict(signatures)
        runtime_payload["condition_repeat_count"] = {key: int(value) for key, value in repeat_counts.items()}
        config["__graph_runtime__"] = runtime_payload
        run.config = config  # type: ignore[assignment]

    def _graph_runtime_payload(self, run: RunModel) -> dict[str, Any]:
        if not isinstance(run.config, dict):
            return {}
        runtime = run.config.get("__graph_runtime__")
        return dict(runtime) if isinstance(runtime, dict) else {}

    def _graph_transition_limit(self, run: RunModel, pipeline: dict[str, Any]) -> int:
        # Keep the default deterministic and cost-safe for accidental loops.
        defaults = 100
        candidates: list[Any] = [
            (run.config or {}).get("graph_max_transitions"),
            (run.config or {}).get("loop_policy", {}).get("max_transitions") if isinstance((run.config or {}).get("loop_policy"), dict) else None,
            pipeline.get("max_transitions"),
        ]
        for raw in candidates:
            if raw is None:
                continue
            try:
                value = int(raw)
            except (TypeError, ValueError):
                continue
            if value > 0:
                return min(value, 10000)
        return defaults

    def _graph_same_condition_false_limit(self, run: RunModel, pipeline: dict[str, Any]) -> int:
        defaults = 3
        candidates: list[Any] = [
            (run.config or {}).get("graph_same_condition_false_limit"),
            (run.config or {}).get("loop_policy", {}).get("max_same_condition_false")
            if isinstance((run.config or {}).get("loop_policy"), dict)
            else None,
            pipeline.get("max_same_condition_false"),
        ]
        for raw in candidates:
            if raw is None:
                continue
            try:
                value = int(raw)
            except (TypeError, ValueError):
                continue
            if value > 0:
                return min(value, 100)
        return defaults

    def _condition_false_signature(self, payload: dict[str, Any]) -> str:
        try:
            return json.dumps(payload, sort_keys=True, ensure_ascii=True)
        except Exception:
            return str(payload)

    def _extract_manual_blocking_reason(self, payload: dict[str, Any]) -> str | None:
        if not isinstance(payload, dict):
            return None

        explicit_reason = payload.get("blocking_reason")
        if isinstance(explicit_reason, str) and explicit_reason.strip():
            return explicit_reason.strip()

        manual_flag_keys = (
            "requires_manual_action",
            "manual_action_required",
            "needs_manual_action",
            "blocked",
        )
        has_manual_flag = any(payload.get(key) is True for key in manual_flag_keys)

        raw_comment = payload.get("comment")
        comment = raw_comment.strip() if isinstance(raw_comment, str) else ""
        comment_l = comment.lower()

        blocker_markers = (
            "cannot",
            "can't",
            "unable",
            "manual",
            "no access",
            "не могу",
            "невозможно",
            "отсутств",
            "ручн",
            "требуются действия",
            "требуется действие",
        )
        github_action_markers = ("pull request", "pull-request", " pr", "git push", "github")
        has_blocker_marker = any(marker in comment_l for marker in blocker_markers)
        has_github_marker = any(marker in comment_l for marker in github_action_markers)

        if has_manual_flag:
            return comment or "Manual action required to continue pipeline"
        if has_blocker_marker and has_github_marker:
            return comment or "Pipeline is blocked by missing repository access"
        return None

    def _resolve_graph_step_instruction(
        self,
        *,
        run_task: str,
        instruction_template: Any,
    ) -> str:
        global_task = str(run_task or "").strip()
        template = str(instruction_template or "").strip()

        if not template:
            return global_task

        rendered = template.replace("{{task}}", global_task).replace("{{run_task}}", global_task)
        if "{{task}}" in template or "{{run_task}}" in template:
            return rendered

        if not global_task:
            return template

        # Keep global task as context only to avoid forcing unrelated acceptance
        # criteria (for example, QA before a PR-creation step).
        return (
            f"{template}\n\n"
            "Context only (do not treat this as mandatory acceptance criteria for this step "
            "unless explicitly requested above):\n"
            f"{global_task}"
        )

    def _event_to_log_level(self, event_type: EventType, payload: dict[str, Any]) -> str:
        if event_type in (EventType.STEP_FAILED, EventType.BUDGET_EXCEEDED, EventType.ACTION_FAILED):
            return "error"
        if event_type == EventType.ACTION_STARTED:
            return "debug"
        if event_type == EventType.RUN_STATUS_CHANGED:
            status = str(payload.get("status", "")).lower()
            if status in {"failed"}:
                return "error"
            if status in {"paused", "needs_clarification", "cancelled"}:
                return "warn"
        if event_type in (EventType.BUDGET_WARNING, EventType.RATE_LIMIT_DETECTED):
            return "warn"
        return "info"

    def _event_to_log_message(self, event_type: EventType, payload: dict[str, Any]) -> str:
        if event_type == EventType.RUN_STATUS_CHANGED:
            status = payload.get("status", "unknown")
            error = payload.get("error")
            blocked_reason = payload.get("blocked_reason")
            if status == "failed" and isinstance(error, str) and error.strip():
                return f"Run status changed: {status} ({error.strip()})"
            if status in {"paused", "needs_clarification"} and isinstance(blocked_reason, str) and blocked_reason.strip():
                return f"Run status changed: {status} ({blocked_reason.strip()})"
            return f"Run status changed: {status}"
        if event_type == EventType.STEP_STARTED:
            return "Step started"
        if event_type == EventType.STEP_COMPLETED:
            return "Step completed"
        if event_type == EventType.STEP_FAILED:
            return f"Step failed: {payload.get('error', 'unknown error')}"
        if event_type == EventType.ACTION_STARTED:
            return f"Action started: {payload.get('action_type', 'unknown')}"
        if event_type == EventType.ACTION_COMPLETED:
            return f"Action completed: {payload.get('action_type', 'unknown')}"
        if event_type == EventType.ACTION_FAILED:
            return f"Action failed: {payload.get('action_type', 'unknown')} ({payload.get('error', 'unknown error')})"
        if event_type == EventType.LLM_INVOKED:
            return (
                "LLM invoked: "
                f"{payload.get('model', 'unknown')} "
                f"(in={payload.get('tokens_in', 0)}, out={payload.get('tokens_out', 0)})"
            )
        if event_type == EventType.ARTIFACT_CREATED:
            path = payload.get("path")
            return f"Artifact created: {path}" if path else "Artifact created"
        return str(event_type)

    def _activate_step(self, step_model: StepModel) -> None:
        status = StepStatus(step_model.status)
        if status in (StepStatus.PENDING, StepStatus.FAILED):
            StepStateMachine.validate_transition(status, StepStatus.READY)
            step_model.status = StepStatus.READY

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
        step_model.failure_reason = error
        step_model.output_summary = error[:500]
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


def _compact_governance_instruction(kind: str) -> str:
    normalized = " ".join((kind or "").strip().lower().split())
    if normalized in {"techlead", "tech_lead", "tech lead"}:
        return (
            "Проанализируй результат Business Architect и выбери минимально необходимую стратегию исполнения. "
            "Если информации недостаточно, запроси уточнение через blocked/needs_retry."
        )
    return "Проведи governance-анализ строго в agent_result_v1."


def _uuid() -> str:
    import uuid

    return str(uuid.uuid4())
