"""Tests for pipeline graph validation."""

from libs.pipeline.service import validate_pipeline_graph


def test_validate_pipeline_graph_valid_minimal() -> None:
    nodes = [
        {"id": "start", "type": "start", "config_json": {}},
        {"id": "agent", "type": "agent", "config_json": {"agent_name": "developer"}},
        {"id": "end", "type": "end", "config_json": {}},
    ]
    edges = [
        {
            "id": "e1",
            "source_node_id": "start",
            "target_node_id": "agent",
            "transition_type": "on_success",
        },
        {
            "id": "e2",
            "source_node_id": "agent",
            "target_node_id": "end",
            "transition_type": "on_success",
        },
        {
            "id": "e3",
            "source_node_id": "agent",
            "target_node_id": "end",
            "transition_type": "on_failure",
        },
    ]

    result = validate_pipeline_graph(nodes=nodes, edges=edges)

    assert result.valid is True
    assert result.errors == []
    assert result.start_node_id == "start"


def test_validate_pipeline_graph_requires_start() -> None:
    nodes = [
        {"id": "agent", "type": "agent", "config_json": {"agent_name": "developer"}},
        {"id": "end", "type": "end", "config_json": {}},
    ]
    edges = [
        {
            "id": "e1",
            "source_node_id": "agent",
            "target_node_id": "end",
            "transition_type": "on_success",
        }
    ]

    result = validate_pipeline_graph(nodes=nodes, edges=edges)

    assert result.valid is False
    assert any("start node" in error.lower() for error in result.errors)


def test_validate_pipeline_graph_condition_needs_true_false() -> None:
    nodes = [
        {"id": "start", "type": "start", "config_json": {}},
        {
            "id": "cond",
            "type": "condition",
            "config_json": {"field": "run.retry_count", "operator": ">=", "value": 1},
        },
        {"id": "end", "type": "end", "config_json": {}},
    ]
    edges = [
        {
            "id": "e1",
            "source_node_id": "start",
            "target_node_id": "cond",
            "transition_type": "on_success",
        },
        {
            "id": "e2",
            "source_node_id": "cond",
            "target_node_id": "end",
            "transition_type": "on_condition_true",
        },
    ]

    result = validate_pipeline_graph(nodes=nodes, edges=edges)

    assert result.valid is False
    assert any("on_condition_false" in error for error in result.errors)


def test_validate_pipeline_graph_disallows_unguarded_cycles() -> None:
    nodes = [
        {"id": "start", "type": "start", "config_json": {}},
        {"id": "agent", "type": "agent", "config_json": {"agent_name": "developer"}},
        {"id": "end", "type": "end", "config_json": {}},
    ]
    edges = [
        {
            "id": "e1",
            "source_node_id": "start",
            "target_node_id": "agent",
            "transition_type": "on_success",
        },
        {
            "id": "e2",
            "source_node_id": "agent",
            "target_node_id": "start",
            "transition_type": "fallback",
        },
        {
            "id": "e3",
            "source_node_id": "agent",
            "target_node_id": "end",
            "transition_type": "on_success",
        },
    ]

    result = validate_pipeline_graph(nodes=nodes, edges=edges)

    assert result.valid is False
    assert any("cycle detected" in error.lower() for error in result.errors)


def test_validate_pipeline_graph_allows_condition_guarded_cycles() -> None:
    nodes = [
        {"id": "start", "type": "start", "config_json": {}},
        {"id": "developer", "type": "agent", "config_json": {"agent_name": "developer"}},
        {"id": "tester", "type": "agent", "config_json": {"agent_name": "tester"}},
        {
            "id": "condition",
            "type": "condition",
            "config_json": {"field": "steps.outputs.tester.tests_passed", "operator": "==", "value": True},
        },
        {"id": "end", "type": "end", "config_json": {}},
    ]
    edges = [
        {"id": "e1", "source_node_id": "start", "target_node_id": "developer", "transition_type": "on_success"},
        {"id": "e2", "source_node_id": "developer", "target_node_id": "tester", "transition_type": "on_success"},
        {"id": "e2f", "source_node_id": "developer", "target_node_id": "end", "transition_type": "on_failure"},
        {"id": "e3", "source_node_id": "tester", "target_node_id": "condition", "transition_type": "on_success"},
        {"id": "e3f", "source_node_id": "tester", "target_node_id": "end", "transition_type": "on_failure"},
        {
            "id": "e4",
            "source_node_id": "condition",
            "target_node_id": "developer",
            "transition_type": "on_condition_false",
            "condition_expression": "step.output.tests_passed == false",
        },
        {"id": "e5", "source_node_id": "condition", "target_node_id": "end", "transition_type": "on_condition_true"},
    ]

    result = validate_pipeline_graph(nodes=nodes, edges=edges)

    assert result.valid is True
    assert result.errors == []
    assert any("cycle detected" in warning.lower() for warning in result.warnings)


def test_validate_pipeline_graph_agent_requires_agent_name() -> None:
    nodes = [
        {"id": "start", "type": "start", "config_json": {}},
        {"id": "agent", "type": "agent", "config_json": {}},
        {"id": "end", "type": "end", "config_json": {}},
    ]
    edges = [
        {
            "id": "e1",
            "source_node_id": "start",
            "target_node_id": "agent",
            "transition_type": "on_success",
        },
        {
            "id": "e2",
            "source_node_id": "agent",
            "target_node_id": "end",
            "transition_type": "on_success",
        },
    ]

    result = validate_pipeline_graph(nodes=nodes, edges=edges)

    assert result.valid is False
    assert any("agent node requires" in error.lower() for error in result.errors)
