"""Build LLM message context for step execution."""

from __future__ import annotations

from pathlib import Path

from libs.domain.schemas import AgentSchema, StepSchema
from libs.registry.loader import load_system_prompt
from libs.runtime.llm_models import LLMMessage


class ContextBuilder:
    """Assembles messages for an LLM call based on agent, step, and prior outputs."""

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

        # Task instruction
        messages.append(LLMMessage(role="user", content=step.instruction))

        return messages

    @staticmethod
    def _load_system_prompt(agent: AgentSchema) -> str:
        if agent.system_prompt.strip():
            return agent.system_prompt
        if agent.root_path:
            return load_system_prompt(Path(agent.root_path))
        return ""
