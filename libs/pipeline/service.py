"""Pipeline definition CRUD and validation service."""

from __future__ import annotations

import uuid
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from sqlalchemy import delete, select

from libs.domain.db.models import (
    PipelineDefinitionModel,
    PipelineEdgeModel,
    PipelineNodeModel,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

NODE_TYPES = {"start", "agent", "condition", "approval", "end"}
TRANSITION_TYPES = {
    "on_success",
    "on_failure",
    "on_condition_true",
    "on_condition_false",
    "on_approved",
    "on_rejected",
    "on_timeout",
    "fallback",
}
ALLOWED_TRANSITIONS_BY_NODE: dict[str, set[str]] = {
    "start": {"on_success"},
    "agent": {"on_success", "on_failure", "on_timeout", "fallback"},
    "condition": {"on_condition_true", "on_condition_false", "fallback"},
    "approval": {"on_approved", "on_rejected", "on_timeout", "fallback"},
    "end": set(),
}


@dataclass(slots=True)
class PipelineValidationResult:
    valid: bool
    errors: list[str]
    warnings: list[str]
    start_node_id: str | None


def _as_node_dict(node: PipelineNodeModel | dict[str, Any]) -> dict[str, Any]:
    if isinstance(node, dict):
        return node
    return {
        "id": node.id,
        "type": node.type,
        "name": node.name,
        "position_x": node.position_x,
        "position_y": node.position_y,
        "config_json": node.config_json or {},
    }


def _as_edge_dict(edge: PipelineEdgeModel | dict[str, Any]) -> dict[str, Any]:
    if isinstance(edge, dict):
        return edge
    return {
        "id": edge.id,
        "source_node_id": edge.source_node_id,
        "target_node_id": edge.target_node_id,
        "transition_type": edge.transition_type,
        "condition_expression": edge.condition_expression,
        "label": edge.label,
        "priority": edge.priority,
    }


def validate_pipeline_graph(
    nodes: list[PipelineNodeModel | dict[str, Any]],
    edges: list[PipelineEdgeModel | dict[str, Any]],
) -> PipelineValidationResult:
    errors: list[str] = []
    warnings: list[str] = []

    node_items = [_as_node_dict(node) for node in nodes]
    edge_items = [_as_edge_dict(edge) for edge in edges]

    if not node_items:
        return PipelineValidationResult(
            valid=False,
            errors=["Pipeline must contain at least one node"],
            warnings=warnings,
            start_node_id=None,
        )

    node_ids = [str(node.get("id", "")) for node in node_items]
    if len(set(node_ids)) != len(node_ids):
        errors.append("Node IDs must be unique")

    edge_ids = [str(edge.get("id", "")) for edge in edge_items]
    if len(set(edge_ids)) != len(edge_ids):
        errors.append("Edge IDs must be unique")

    nodes_by_id = {str(node.get("id", "")): node for node in node_items if node.get("id")}

    starts = [node for node in node_items if node.get("type") == "start"]
    ends = [node for node in node_items if node.get("type") == "end"]

    if len(starts) == 0:
        errors.append("Pipeline must have exactly one start node (none found)")
    elif len(starts) > 1:
        errors.append("Pipeline must have exactly one start node (multiple found)")

    if len(ends) == 0:
        errors.append("Pipeline must contain at least one end node")

    adjacency: dict[str, list[str]] = defaultdict(list)
    reverse_adjacency: dict[str, list[str]] = defaultdict(list)
    outgoing_edges: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for edge in edge_items:
        source = str(edge.get("source_node_id", ""))
        target = str(edge.get("target_node_id", ""))
        transition_type = str(edge.get("transition_type", ""))

        if source not in nodes_by_id:
            errors.append(f"Edge '{edge.get('id', '')}': source node '{source}' not found")
            continue
        if target not in nodes_by_id:
            errors.append(f"Edge '{edge.get('id', '')}': target node '{target}' not found")
            continue
        if source == target:
            errors.append(f"Edge '{edge.get('id', '')}': self-loop is not allowed in MVP")

        source_type = str(nodes_by_id[source].get("type", ""))
        if transition_type not in TRANSITION_TYPES:
            errors.append(
                f"Edge '{edge.get('id', '')}': unsupported transition type '{transition_type}'"
            )
        elif transition_type not in ALLOWED_TRANSITIONS_BY_NODE.get(source_type, set()):
            errors.append(
                "Edge "
                f"'{edge.get('id', '')}': transition '{transition_type}' is not allowed for '{source_type}' node"
            )

        adjacency[source].append(target)
        reverse_adjacency[target].append(source)
        outgoing_edges[source].append(edge)

    for node in node_items:
        node_id = str(node.get("id", ""))
        node_type = str(node.get("type", ""))
        config = node.get("config_json") if isinstance(node.get("config_json"), dict) else {}

        if node_type not in NODE_TYPES:
            errors.append(f"Node '{node_id}': unsupported node type '{node_type}'")
            continue

        if node_type == "agent":
            agent_name = str(config.get("agent_name", "")).strip()
            agent_id = str(config.get("agent_id", "")).strip()
            if not agent_name and not agent_id:
                errors.append(f"Node '{node_id}': agent node requires 'agent_name' or 'agent_id'")

        if node_type == "condition":
            field = str(config.get("field", "")).strip()
            operator = str(config.get("operator", "")).strip()
            has_expression = bool(str(config.get("expression", "")).strip())
            if not has_expression and (not field or not operator or "value" not in config):
                errors.append(
                    f"Node '{node_id}': condition node requires expression or field/operator/value"
                )

        node_outgoing = outgoing_edges.get(node_id, [])
        transition_types = {str(edge.get("transition_type", "")) for edge in node_outgoing}

        if node_type == "start" and "on_success" not in transition_types:
            errors.append(f"Node '{node_id}': start node must have an 'on_success' edge")

        if node_type == "agent":
            if "on_success" not in transition_types:
                errors.append(f"Node '{node_id}': agent node must have an 'on_success' edge")
            if "on_failure" not in transition_types and "fallback" not in transition_types:
                errors.append(
                    f"Node '{node_id}': agent node must have 'on_failure' or 'fallback' edge"
                )

        if node_type == "condition":
            if "on_condition_true" not in transition_types:
                errors.append(f"Node '{node_id}': condition node must have 'on_condition_true' edge")
            if "on_condition_false" not in transition_types:
                errors.append(f"Node '{node_id}': condition node must have 'on_condition_false' edge")

        if node_type == "approval":
            if "on_approved" not in transition_types:
                errors.append(f"Node '{node_id}': approval node must have 'on_approved' edge")
            if "on_rejected" not in transition_types:
                errors.append(f"Node '{node_id}': approval node must have 'on_rejected' edge")

        if node_type != "end" and not node_outgoing:
            errors.append(f"Node '{node_id}': non-end node has no outgoing edges")

    start_node_id = str(starts[0].get("id")) if len(starts) == 1 else None

    if start_node_id and start_node_id in nodes_by_id:
        reachable: set[str] = set()
        queue: deque[str] = deque([start_node_id])

        while queue:
            current = queue.popleft()
            if current in reachable:
                continue
            reachable.add(current)
            for nxt in adjacency.get(current, []):
                if nxt not in reachable:
                    queue.append(nxt)

        unreachable = [nid for nid in nodes_by_id if nid not in reachable]
        if unreachable:
            errors.append(f"Unreachable nodes detected: {', '.join(sorted(unreachable))}")

        if not any(str(node.get("id")) in reachable for node in ends):
            errors.append("No reachable end node from start node")

    isolated_nodes = [
        node_id
        for node_id in nodes_by_id
        if not adjacency.get(node_id) and not reverse_adjacency.get(node_id)
    ]
    if isolated_nodes:
        errors.append(f"Isolated nodes detected: {', '.join(sorted(isolated_nodes))}")

    # Cycle detection with explicit loop policy support
    # Rules:
    # - unguarded cycles are invalid;
    # - cycles that include a condition node / condition expression / explicit loop policy are allowed.
    index = 0
    stack: list[str] = []
    indices: dict[str, int] = {}
    lowlinks: dict[str, int] = {}
    on_stack: set[str] = set()
    components: list[list[str]] = []

    def _strong_connect(node_id: str) -> None:
        nonlocal index
        indices[node_id] = index
        lowlinks[node_id] = index
        index += 1
        stack.append(node_id)
        on_stack.add(node_id)

        for nxt in adjacency.get(node_id, []):
            if nxt not in indices:
                _strong_connect(nxt)
                lowlinks[node_id] = min(lowlinks[node_id], lowlinks[nxt])
            elif nxt in on_stack:
                lowlinks[node_id] = min(lowlinks[node_id], indices[nxt])

        if lowlinks[node_id] == indices[node_id]:
            component: list[str] = []
            while stack:
                current = stack.pop()
                on_stack.remove(current)
                component.append(current)
                if current == node_id:
                    break
            components.append(component)

    for node_id in nodes_by_id:
        if node_id not in indices:
            _strong_connect(node_id)

    cycle_components: list[list[str]] = []
    for component in components:
        if len(component) > 1:
            cycle_components.append(component)
            continue
        single = component[0]
        if single in adjacency.get(single, []):
            cycle_components.append(component)

    guarded_transitions = {
        "on_condition_true",
        "on_condition_false",
        "on_failure",
        "on_rejected",
    }

    for component in cycle_components:
        component_set = set(component)
        component_edges = [
            edge
            for edge in edge_items
            if str(edge.get("source_node_id", "")) in component_set
            and str(edge.get("target_node_id", "")) in component_set
        ]
        component_nodes = [nodes_by_id[node_id] for node_id in component]

        has_condition_node = any(str(node.get("type", "")) == "condition" for node in component_nodes)
        has_guarded_transition = any(
            str(edge.get("transition_type", "")) in guarded_transitions
            for edge in component_edges
        )
        has_condition_expression = any(
            bool(str(edge.get("condition_expression", "")).strip())
            for edge in component_edges
        )
        has_explicit_loop_policy = any(
            isinstance(node.get("config_json"), dict)
            and isinstance(node.get("config_json", {}).get("loop_policy"), dict)
            for node in component_nodes
        )

        component_label = ", ".join(sorted(component))
        if has_condition_node or has_guarded_transition or has_condition_expression or has_explicit_loop_policy:
            warnings.append(
                f"Cycle detected ({component_label}) and allowed due to guard condition / loop policy"
            )
        else:
            errors.append(
                f"Cycle detected ({component_label}) without explicit loop policy"
            )

    return PipelineValidationResult(
        valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
        start_node_id=start_node_id,
    )


class PipelineService:
    """CRUD and projection utilities for pipeline definitions."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_definitions(
        self,
        *,
        is_template: bool | None = None,
        workspace_id: str | None = None,
    ) -> list[PipelineDefinitionModel]:
        stmt = select(PipelineDefinitionModel).order_by(PipelineDefinitionModel.updated_at.desc())
        if is_template is not None:
            stmt = stmt.where(PipelineDefinitionModel.is_template == is_template)
        if workspace_id:
            stmt = stmt.where(PipelineDefinitionModel.workspace_id == workspace_id)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_definition(self, pipeline_id: str) -> PipelineDefinitionModel | None:
        result = await self.session.execute(
            select(PipelineDefinitionModel).where(PipelineDefinitionModel.id == pipeline_id)
        )
        return result.scalar_one_or_none()

    async def get_nodes(self, pipeline_id: str) -> list[PipelineNodeModel]:
        result = await self.session.execute(
            select(PipelineNodeModel)
            .where(PipelineNodeModel.pipeline_id == pipeline_id)
            .order_by(PipelineNodeModel.created_at.asc())
        )
        return list(result.scalars().all())

    async def get_edges(self, pipeline_id: str) -> list[PipelineEdgeModel]:
        result = await self.session.execute(
            select(PipelineEdgeModel)
            .where(PipelineEdgeModel.pipeline_id == pipeline_id)
            .order_by(PipelineEdgeModel.priority.asc(), PipelineEdgeModel.created_at.asc())
        )
        return list(result.scalars().all())

    async def create_definition(
        self,
        *,
        name: str,
        description: str,
        workspace_id: str | None,
        status: str,
        is_template: bool,
        created_by: str,
        nodes: list[dict[str, Any]],
        edges: list[dict[str, Any]],
    ) -> PipelineDefinitionModel:
        definition = PipelineDefinitionModel(
            id=str(uuid.uuid4()),
            workspace_id=workspace_id,
            name=name,
            description=description,
            status=status,
            is_template=is_template,
            created_by=created_by,
            version=1,
        )
        self.session.add(definition)
        await self.session.flush()

        await self._replace_graph(definition.id, nodes=nodes, edges=edges)
        await self.session.commit()
        await self.session.refresh(definition)
        return definition

    async def update_definition(
        self,
        definition: PipelineDefinitionModel,
        *,
        name: str | None,
        description: str | None,
        status: str | None,
        is_template: bool | None,
        nodes: list[dict[str, Any]] | None,
        edges: list[dict[str, Any]] | None,
    ) -> PipelineDefinitionModel:
        graph_updated = nodes is not None or edges is not None

        if name is not None:
            definition.name = name
        if description is not None:
            definition.description = description
        if status is not None:
            definition.status = status
        if is_template is not None:
            definition.is_template = is_template

        if graph_updated:
            current_nodes = nodes if nodes is not None else [
                _as_node_dict(node) for node in await self.get_nodes(definition.id)
            ]
            current_edges = edges if edges is not None else [
                _as_edge_dict(edge) for edge in await self.get_edges(definition.id)
            ]
            await self._replace_graph(definition.id, nodes=current_nodes, edges=current_edges)
            definition.version = int(definition.version) + 1

        await self.session.commit()
        await self.session.refresh(definition)
        return definition

    async def duplicate_definition(
        self,
        definition: PipelineDefinitionModel,
        *,
        as_template: bool | None = None,
    ) -> PipelineDefinitionModel:
        nodes = [_as_node_dict(node) for node in await self.get_nodes(definition.id)]
        edges = [_as_edge_dict(edge) for edge in await self.get_edges(definition.id)]

        is_template = definition.is_template if as_template is None else as_template

        return await self.create_definition(
            name=f"{definition.name} (Copy)",
            description=definition.description,
            workspace_id=definition.workspace_id,
            status="draft",
            is_template=is_template,
            created_by=definition.created_by,
            nodes=nodes,
            edges=edges,
        )

    async def serialize_definition(self, definition: PipelineDefinitionModel) -> dict[str, Any]:
        nodes = await self.get_nodes(definition.id)
        edges = await self.get_edges(definition.id)
        validation = validate_pipeline_graph(nodes=nodes, edges=edges)

        return {
            "id": definition.id,
            "workspace_id": definition.workspace_id,
            "name": definition.name,
            "description": definition.description,
            "version": definition.version,
            "status": definition.status,
            "is_template": definition.is_template,
            "created_by": definition.created_by,
            "created_at": definition.created_at,
            "updated_at": definition.updated_at,
            "nodes": [_as_node_dict(node) for node in nodes],
            "edges": [_as_edge_dict(edge) for edge in edges],
            "validation": {
                "valid": validation.valid,
                "errors": validation.errors,
                "warnings": validation.warnings,
            },
        }

    async def build_run_graph_payload(self, definition: PipelineDefinitionModel) -> dict[str, Any]:
        nodes = [_as_node_dict(node) for node in await self.get_nodes(definition.id)]
        edges = [_as_edge_dict(edge) for edge in await self.get_edges(definition.id)]
        validation = validate_pipeline_graph(nodes=nodes, edges=edges)

        if not validation.valid:
            raise ValueError("Pipeline definition is invalid")

        return {
            "version": "graph_v1",
            "definition_id": definition.id,
            "definition_version": definition.version,
            "start_node_id": validation.start_node_id,
            "nodes": nodes,
            "edges": edges,
        }

    async def _replace_graph(
        self,
        pipeline_id: str,
        *,
        nodes: list[dict[str, Any]],
        edges: list[dict[str, Any]],
    ) -> None:
        existing_node_ids = set(
            (
                await self.session.execute(
                    select(PipelineNodeModel.id).where(PipelineNodeModel.pipeline_id == pipeline_id)
                )
            ).scalars().all()
        )
        existing_edge_ids = set(
            (
                await self.session.execute(
                    select(PipelineEdgeModel.id).where(PipelineEdgeModel.pipeline_id == pipeline_id)
                )
            ).scalars().all()
        )

        node_id_map: dict[str, str] = {}
        for node in nodes:
            local_id = str(node.get("id") or uuid.uuid4())
            if local_id in existing_node_ids:
                node_id_map[local_id] = local_id
            else:
                node_id_map[local_id] = _scoped_uuid(pipeline_id, f"node:{local_id}")

        edge_id_map: dict[str, str] = {}
        for edge in edges:
            local_id = str(edge.get("id") or uuid.uuid4())
            if local_id in existing_edge_ids:
                edge_id_map[local_id] = local_id
            else:
                edge_id_map[local_id] = _scoped_uuid(pipeline_id, f"edge:{local_id}")

        await self.session.execute(
            delete(PipelineEdgeModel).where(PipelineEdgeModel.pipeline_id == pipeline_id)
        )
        await self.session.execute(
            delete(PipelineNodeModel).where(PipelineNodeModel.pipeline_id == pipeline_id)
        )

        for node in nodes:
            local_id = str(node.get("id") or "")
            internal_node_id = node_id_map.get(local_id, _scoped_uuid(pipeline_id, f"node:{local_id}"))
            self.session.add(
                PipelineNodeModel(
                    id=internal_node_id,
                    pipeline_id=pipeline_id,
                    type=str(node.get("type", "agent")),
                    name=str(node.get("name", "")),
                    position_x=float(node.get("position_x", 0.0) or 0.0),
                    position_y=float(node.get("position_y", 0.0) or 0.0),
                    config_json=node.get("config_json") if isinstance(node.get("config_json"), dict) else {},
                )
            )

        for edge in edges:
            local_edge_id = str(edge.get("id") or "")
            source_local = str(edge.get("source_node_id", ""))
            target_local = str(edge.get("target_node_id", ""))
            self.session.add(
                PipelineEdgeModel(
                    id=edge_id_map.get(local_edge_id, _scoped_uuid(pipeline_id, f"edge:{local_edge_id}")),
                    pipeline_id=pipeline_id,
                    source_node_id=node_id_map.get(
                        source_local, _scoped_uuid(pipeline_id, f"node:{source_local}")
                    ),
                    target_node_id=node_id_map.get(
                        target_local, _scoped_uuid(pipeline_id, f"node:{target_local}")
                    ),
                    transition_type=str(edge.get("transition_type", "on_success")),
                    condition_expression=(
                        str(edge.get("condition_expression"))
                        if edge.get("condition_expression") is not None
                        else None
                    ),
                    label=str(edge.get("label", "")),
                    priority=int(edge.get("priority", 0) or 0),
                )
            )


def _scoped_uuid(scope_id: str, value: str) -> str:
    return str(uuid.uuid5(uuid.UUID(scope_id), value))
