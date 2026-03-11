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
        "sql architect",
        "sql architector",
        "senior backend architect",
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

        # Prior step outputs as context
        if prior_outputs:
            context_text = "\n\n---\n\n".join(prior_outputs)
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

        action_contract = self._build_action_contract(agent)
        if action_contract:
            messages.append(
                LLMMessage(
                    role="user",
                    content=action_contract,
                )
            )

        return messages

    @staticmethod
    def _load_system_prompt(agent: AgentSchema) -> str:
        if agent.system_prompt.strip():
            return agent.system_prompt
        if agent.root_path:
            return load_system_prompt(Path(agent.root_path))
        return ""

    @staticmethod
    def _build_action_contract(agent: AgentSchema) -> str:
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
        if "platform.approvals.handle" in grants:
            available_actions.append(
                '- `{"type":"platform.approvals.handle","approval_id":"<id>","decision":"approve|reject","comment":"..."}`'
            )

        if not available_actions:
            return ""

        return (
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
            "Use this exact shape:\n"
            "{"
            '"version":"agent_result_v1",'
            f'"agent_role":"{agent_name}",'
            '"status":"success|blocked|needs_retry|failed|handoff",'
            '"summary":"...",'
            '"result":{"task_type":"...","scope":"...","constraints":[],"acceptance_criteria":[],"risks":[]},'
            '"decision":{"type":"handoff|complete_step|blocked|needs_retry|fail_step","target":{"agent":"...","mode":"single_agent|pipeline","reason":"..."}},"actions":[]'
            "}\n"
            "If information is missing, reflect it in `result` and `decision`, but still stay inside the JSON envelope."
        )
