"""Capability-based agent routing."""

from __future__ import annotations

from libs.domain.schemas import AgentSchema


class CapabilityRouter:
    """Routes tasks to agents based on capability matching."""

    def __init__(self, agents: dict[str, AgentSchema]) -> None:
        self.agents = agents

    def find_best(
        self,
        required_capabilities: list[str],
        fallbacks: list[str] | None = None,
    ) -> AgentSchema | None:
        """Find the best agent for the required capabilities.

        Ranks by: capability coverage → quality score → cost efficiency.
        """
        candidates = self._rank_candidates(required_capabilities)

        if candidates:
            return candidates[0]

        # Try fallbacks
        if fallbacks:
            for name in fallbacks:
                if name in self.agents:
                    return self.agents[name]

        return None

    def find_all(self, capability: str) -> list[AgentSchema]:
        """Find all agents with a specific capability."""
        return [a for a in self.agents.values() if capability in a.capabilities]

    def _rank_candidates(self, required: list[str]) -> list[AgentSchema]:
        """Rank agents by capability match score and quality."""
        scored: list[tuple[float, AgentSchema]] = []

        for agent in self.agents.values():
            match_count = sum(1 for cap in required if cap in agent.capabilities)
            if match_count == 0:
                continue

            coverage = match_count / len(required) if required else 0
            # Combine coverage (primary) with quality_score (secondary)
            score = coverage * 100 + agent.quality_score

            scored.append((score, agent))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [agent for _, agent in scored]
