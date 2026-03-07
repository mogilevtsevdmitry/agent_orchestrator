"""DAG-based pipeline executor with fan-out/fan-in support."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class NodeType(StrEnum):
    AGENT_STEP = "agent_step"
    APPROVAL_GATE = "approval_gate"
    CONDITION = "condition"
    MERGE = "merge"
    DELAY = "delay"
    TERMINAL = "terminal"


@dataclass
class DAGNode:
    id: str
    node_type: NodeType = NodeType.AGENT_STEP
    agent_name: str = ""
    instruction: str = ""
    dependencies: list[str] = field(default_factory=list)
    condition: str | None = None  # For condition nodes: expression to evaluate
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class DAG:
    nodes: dict[str, DAGNode] = field(default_factory=dict)

    def add_node(self, node: DAGNode) -> None:
        self.nodes[node.id] = node

    def get_ready_nodes(self, completed: set[str]) -> list[DAGNode]:
        """Find nodes whose dependencies are all completed."""
        ready = []
        for node in self.nodes.values():
            if node.id in completed:
                continue
            if all(dep in completed for dep in node.dependencies):
                ready.append(node)
        return ready

    def topological_sort(self) -> list[str]:
        """Return nodes in topological order."""
        in_degree: dict[str, int] = defaultdict(int)
        for node in self.nodes.values():
            if node.id not in in_degree:
                in_degree[node.id] = 0
            for dep in node.dependencies:
                in_degree[node.id] += 1

        queue = [nid for nid, deg in in_degree.items() if deg == 0]
        result: list[str] = []

        while queue:
            nid = queue.pop(0)
            result.append(nid)
            for node in self.nodes.values():
                if nid in node.dependencies:
                    in_degree[node.id] -= 1
                    if in_degree[node.id] == 0:
                        queue.append(node.id)

        if len(result) != len(self.nodes):
            msg = "Cycle detected in DAG"
            raise ValueError(msg)

        return result

    def validate(self) -> list[str]:
        """Validate DAG structure. Returns list of errors."""
        errors: list[str] = []

        # Check all dependencies exist
        for node in self.nodes.values():
            for dep in node.dependencies:
                if dep not in self.nodes:
                    errors.append(f"Node '{node.id}': dependency '{dep}' not found")

        # Check for cycles
        try:
            self.topological_sort()
        except ValueError:
            errors.append("DAG contains a cycle")

        # Check terminal nodes exist
        has_terminal = any(n.node_type == NodeType.TERMINAL for n in self.nodes.values())
        if not has_terminal and self.nodes:
            errors.append("DAG has no terminal node")

        return errors
