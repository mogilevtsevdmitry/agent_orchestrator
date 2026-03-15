"""Build LLM message context for step execution."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

from libs.registry.loader import load_system_prompt
from libs.runtime.llm_models import LLMMessage

if TYPE_CHECKING:
    from libs.domain.schemas import AgentSchema, StepSchema


class ContextBuilder:
    """Assembles messages for an LLM call based on agent, step, and prior outputs."""

    GOVERNANCE_AGENT_NAMES: ClassVar[set[str]] = {
        "business architect",
        "tech lead",
    }

    def build(
        self,
        agent: AgentSchema,
        step: StepSchema,
        prior_outputs: list[str] | None = None,
        knowledge_snippets: list[str] | None = None,
    ) -> list[LLMMessage]:
        messages: list[LLMMessage] = []

        # System prompt from agent files
        system_prompt = self._load_system_prompt(agent)
        if system_prompt:
            messages.append(LLMMessage(role="system", content=system_prompt))

        # Prior step outputs as context (truncated to avoid token overflow)
        if prior_outputs:
            truncated = [self._truncate_prior_output(o) for o in prior_outputs]
            context_text = "\n\n---\n\n".join(truncated)
            messages.append(
                LLMMessage(
                    role="user",
                    content=f"Previous step outputs for context:\n\n{context_text}",
                )
            )

        # Retrieved knowledge chunks as contextual grounding
        if knowledge_snippets:
            knowledge_text = "\n\n---\n\n".join(knowledge_snippets)
            messages.append(
                LLMMessage(
                    role="user",
                    content=f"Knowledge context:\n\n{knowledge_text}",
                )
            )

        if step.input_data:
            try:
                execution_context = json.dumps(step.input_data, ensure_ascii=False, indent=2)
            except Exception:
                execution_context = str(step.input_data)
            messages.append(
                LLMMessage(
                    role="user",
                    content=f"Execution context:\n\n{execution_context}",
                )
            )

        # Task instruction
        messages.append(LLMMessage(role="user", content=step.instruction))

        action_contract = self._build_action_contract(agent, step)
        if action_contract:
            messages.append(
                LLMMessage(
                    role="user",
                    content=action_contract,
                )
            )

        return messages

    # Max characters per prior output to avoid token overflow in long pipelines
    _MAX_PRIOR_OUTPUT_CHARS = 20000

    @staticmethod
    def _truncate_prior_output(text: str, max_chars: int = 20000) -> str:
        """Truncate a prior step output, keeping the beginning and end."""
        if len(text) <= max_chars:
            return text
        half = max_chars // 2
        return (
            text[:half]
            + "\n\n... [сокращено для контекста — полный отчёт доступен в артефактах] ...\n\n"
            + text[-half:]
        )

    @staticmethod
    def _load_system_prompt(agent: AgentSchema) -> str:
        if agent.system_prompt.strip():
            return agent.system_prompt
        if agent.root_path:
            return load_system_prompt(Path(agent.root_path))
        return ""

    @staticmethod
    def _build_action_contract(agent: AgentSchema, step: StepSchema) -> str:
        if ContextBuilder._is_governance_agent(agent):
            return ContextBuilder._build_governance_contract(agent)

        grants = set(agent.tool_grants or [])
        available_actions: list[str] = []

        if {"system.read", "system.file_read"} & grants:
            available_actions.append(
                '- `{"type":"system.file.read","path":"relative/path.txt"}`'
            )
        if {"system.edit", "system.file_write"} & grants:
            available_actions.append(
                '- `{"type":"system.file.write","path":"relative/path.txt","content":"..."}`'
            )
        if "system.shell" in grants:
            available_actions.append(
                '- `{"type":"system.shell.run","command":"npm test","cwd":"."}`'
            )
        if "system.network" in grants:
            available_actions.append(
                '- `{"type":"system.network.fetch","url":"https://example.com","method":"GET"}`'
            )
        if "github.repo.read" in grants:
            available_actions.append(
                '- `{"type":"github.repo.read","repository":"owner/repo"}`'
            )
            available_actions.append(
                '- `{"type":"github.pr.read","repository":"owner/repo","pr_number":123}`'
            )
        if "github.repo.create" in grants:
            available_actions.append(
                '- `{"type":"github.repo.create","name":"new-repo","private":true}`'
            )
        if "github.pr.create" in grants:
            available_actions.append(
                '- `{"type":"github.pr.create","repository":"owner/repo","title":"...","body":"...","readme_content":"# README"}`'
            )
        if "github.pr.comment" in grants:
            available_actions.append(
                '- `{"type":"github.pr.comment","repository":"owner/repo","pr_number":123,"body":"..."}`'
            )
        if "github.workflow.run" in grants:
            available_actions.append(
                '- `{"type":"github.workflow.run","repository":"owner/repo","workflow_id":"ci.yml","ref":"main","inputs":{}}`'
            )
        if "platform.runs.view" in grants:
            available_actions.append('- `{"type":"platform.runs.view","limit":20}`')
        if "platform.logs.view" in grants:
            available_actions.append('- `{"type":"platform.logs.view","run_id":"<run-id>","limit":50}`')
        if "platform.artifacts.view" in grants:
            available_actions.append(
                '- `{"type":"platform.artifacts.view","run_id":"<run-id>","limit":50}`'
            )
        if ContextBuilder._step_requests_downloadable_artifact(step):
            available_actions.append(
                '- `{"type":"platform.artifact.create","filename":"review-report.md","content":"# Review report\\n\\n...","mime_type":"text/markdown"}`'
            )
        if "platform.approvals.handle" in grants:
            available_actions.append(
                '- `{"type":"platform.approvals.handle","approval_id":"<id>","decision":"approve|reject","comment":"..."}`'
            )

        if not available_actions:
            return ""

        contract = (
            "If real side effects are required, return STRICT JSON object with optional "
            "`actions` array. Do not emit XML-like `<tool_call>` blocks. "
            "For GitHub repositories, use `github.repo.read` instead of `system.file.read`. "
            "If you read data first, continue within the same step and then return the final result. "
            "For Pull Request tasks, include README markdown in `readme_md` or in "
            "`github.pr.create.readme_content`. Example:\n"
            "{\"summary\":\"...\",\"actions\":[...]}\n"
            "Allowed action objects for this agent:\n"
            + "\n".join(available_actions)
            + "\nDo not claim external action success in plain text without a matching action."
        )
        if ContextBuilder._step_requests_downloadable_artifact(step):
            contract += (
                "\nThe user explicitly requested a downloadable report/file. "
                "Do not return only prose in the final answer. "
                "You must create the file via `platform.artifact.create` with a meaningful filename."
            )
        execution_phase_contract = ContextBuilder._build_execution_phase_contract(step)
        if execution_phase_contract:
            contract += "\n" + execution_phase_contract
        review_report_contract = ContextBuilder._build_review_report_contract(agent, step)
        if review_report_contract:
            contract += "\n" + review_report_contract
        return contract

    @staticmethod
    def _step_requests_downloadable_artifact(step: StepSchema) -> bool:
        texts = [
            str(step.title or "").strip().lower(),
            str(step.instruction or "").strip().lower(),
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

    @staticmethod
    def _build_execution_phase_contract(step: StepSchema) -> str:
        input_data = step.input_data if isinstance(step.input_data, dict) else {}
        if str(input_data.get("phase", "")).strip() != "execution":
            return ""

        title = str(step.title or "").strip().lower()
        instruction = str(step.instruction or "").strip().lower()
        combined = f"{title}\n{instruction}"

        if any(marker in combined for marker in ("архитект", "design", "blueprint", "проектирован")) and not any(
            marker in combined for marker in ("реализ", "implement", "внедр", "build", "созд")
        ):
            return (
                "This is an execution-phase architecture/design step. "
                "Return the final architecture package in this step. "
                "Do not hand off to another executor from this step. "
                "Do not emit `recommended_executor_role` or `decision.target.agent` that delegates further work. "
                "If you need project context first, you may read it, but the final answer of this step must be the design package itself."
            )

        return (
            "This is an execution-phase implementation step. You are already the assigned executor. "
            "Do not return only architecture, blueprint, planning notes, `recommended_executor_role`, or `decision.target.agent` for another developer. "
            "You may inspect the project first, but within the same step you must proceed to real implementation actions such as "
            "`system.file.write` and/or `system.shell.run`. "
            "If `Execution context.project_context.source_type` is `local_path`, prefer local project actions over GitHub repository actions. "
            "Do not finish the step after read-only inspection."
        )

    @staticmethod
    def _build_review_report_contract(agent: AgentSchema, step: StepSchema) -> str:
        if not ContextBuilder._is_review_agent(agent=agent, step=step):
            return ""

        contract = (
            "This is a review/validation step. Return a substantive `agent_result_v1` payload, not a shallow checklist. "
            "Your `result` should be rich enough to render a long-form report comparable to a senior staff review. "
            "Include, when available: `verdict`, `scope`, `pr_summary`, `strengths`, `findings`, `inline_comments`, "
            "`required_fixes`, `non_blocking_suggestions`, `deferred_items`, `risks`, `context_gaps`, and `recommended_resolution`. "
            "For every important finding include concrete location, why it matters, and a precise remediation. "
            "When possible, add `code_quote`, `line_start`, `line_end`, `example_fix`, `merge_blocker_reason`, and `confidence`. "
            "Do not collapse structured items into short generic bullets like 'improve security' or 'refactor code'. "
            "Preferred JSON shape:\n"
            "{"
            '"version":"agent_result_v1",'
            f'"agent_role":"{agent.name or agent.role or "code-review"}",'
            '"status":"success",'
            '"summary":"2-4 sentence executive summary",'
            '"result":{'
            '"verdict":"approve|request_changes|blocked",'
            '"scope":"path/to/file.tsx",'
            '"pr_summary":"what the code does and overall state",'
            '"strengths":["..."],'
            '"findings":[{"id":"CR-001","severity":"blocker|major|minor|info","category":"security","where":"file.tsx:57","line_start":57,"line_end":57,"problem":"...","why_it_matters":"...","proposal":"...","code_quote":"...","example_fix":"...","blocks_merge":true,"merge_blocker_reason":"...","confidence":0.92}],'
            '"inline_comments":[{"path":"file.tsx","line":57,"title":"...","comment":"...","suggestion":"..."}],'
            '"required_fixes":["..."],'
            '"non_blocking_suggestions":[{"category":"maintainability","suggestion":"..."}],'
            '"deferred_items":["..."],'
            '"risks":["..."],'
            '"context_gaps":["..."],'
            '"recommended_resolution":"ordered remediation plan"'
            "},"
            '"actions":[]'
            "}"
        )
        if ContextBuilder._step_requests_downloadable_artifact(step):
            contract += (
                "\nBecause the user requested a downloadable report, make the structured review payload complete enough "
                "for the platform to build a detailed markdown report with sections for summary, strengths, blockers, "
                "major/minor findings, inline comments, deferred items, risks, and final recommendation."
            )
        return contract

    @staticmethod
    def _is_review_agent(*, agent: AgentSchema, step: StepSchema) -> bool:
        labels = [
            " ".join((agent.name or "").strip().lower().split()),
            " ".join((agent.role or "").strip().lower().split()),
            str(step.title or "").strip().lower(),
            str(step.instruction or "").strip().lower(),
        ]
        review_markers = ("review", "code review", "код-ревью", "ревью", "qa", "test")
        return any(marker in label for label in labels for marker in review_markers if label)

    @staticmethod
    def _is_governance_agent(agent: AgentSchema) -> bool:
        labels = {
            " ".join((agent.name or "").strip().lower().split()),
            " ".join((agent.role or "").strip().lower().split()),
        }
        return any(label in ContextBuilder.GOVERNANCE_AGENT_NAMES for label in labels if label)

    @staticmethod
    def _build_governance_contract(agent: AgentSchema) -> str:
        agent_name = agent.name or agent.role or "governance agent"
        return (
            f"{agent_name} must return ONLY a strict JSON object in `agent_result_v1` format. "
            "No markdown, no prose outside JSON, no fenced code blocks, no XML-like tool calls. "
            "This is a governance/pre-analysis step: `actions` must always be an empty array. "
            "Business Architect and Tech Lead must decide whether the task can be executed now, "
            "whether clarification is required, and whether one executor is enough or a pipeline is needed. "
            "Business Architect must always hand off to Tech Lead using "
            "`Execution context.available_agents[*].key` and set `decision.target.agent_key` to the exact key of Tech Lead. "
            "Tech Lead must use only agent keys from `Execution context.available_execution_agents[*].key` when assigning executors. "
            "Set `decision.target.agent_key` and `result.execution_plan[*].agent_key` to those exact keys from the system list. "
            "Do not invent new agent names or generic roles that are missing in the system. "
            "If none of the listed executors fit, return `blocked` or `needs_retry` instead of fabricating a role. "
            "If clarification is required, set status=`blocked` or `needs_retry`, add concrete missing questions "
            "in `result.questions` or `result.missing_information`, and explain the reason in `decision.target.reason`. "
            "If Tech Lead chooses pipeline mode, return `result.execution_plan` as an array of steps with "
            "`agent_key`, `title`, and `instruction`. "
            "Use this exact shape:\n"
            "{"
            '"version":"agent_result_v1",'
            f'"agent_role":"{agent_name}",'
            '"status":"success|blocked|needs_retry|failed|handoff",'
            '"summary":"...",'
            '"result":{"task_type":"...","scope":"...","title":"...","constraints":[],"acceptance_criteria":[],"risks":[],"questions":[],"missing_information":[],"execution_plan":[{"agent_key":"...","title":"...","instruction":"..."}]},'
            '"decision":{"type":"handoff|complete_step|blocked|needs_retry|fail_step","target":{"agent_key":"...","agent":"...","mode":"single_agent|pipeline","reason":"..."}},"actions":[]'
            "}\n"
            "If information is missing, reflect it in `result` and `decision`, but still stay inside the JSON envelope."
        )
