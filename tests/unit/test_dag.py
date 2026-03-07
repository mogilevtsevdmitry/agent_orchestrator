"""Tests for DAG executor."""

import pytest

from libs.engine.dag_executor import DAG, DAGNode, NodeType


class TestDAG:
    def test_simple_linear(self) -> None:
        dag = DAG()
        dag.add_node(DAGNode(id="a", instruction="step A"))
        dag.add_node(DAGNode(id="b", dependencies=["a"], instruction="step B"))
        dag.add_node(DAGNode(id="c", dependencies=["b"], node_type=NodeType.TERMINAL))

        order = dag.topological_sort()
        assert order.index("a") < order.index("b")
        assert order.index("b") < order.index("c")

    def test_fan_out(self) -> None:
        dag = DAG()
        dag.add_node(DAGNode(id="a", instruction="start"))
        dag.add_node(DAGNode(id="b", dependencies=["a"], instruction="branch 1"))
        dag.add_node(DAGNode(id="c", dependencies=["a"], instruction="branch 2"))
        dag.add_node(DAGNode(id="d", dependencies=["b", "c"], node_type=NodeType.TERMINAL))

        order = dag.topological_sort()
        assert order[0] == "a"
        assert order[-1] == "d"
        # b and c can be in any order but both before d
        assert order.index("b") < order.index("d")
        assert order.index("c") < order.index("d")

    def test_cycle_detected(self) -> None:
        dag = DAG()
        dag.add_node(DAGNode(id="a", dependencies=["c"]))
        dag.add_node(DAGNode(id="b", dependencies=["a"]))
        dag.add_node(DAGNode(id="c", dependencies=["b"]))

        with pytest.raises(ValueError, match="Cycle"):
            dag.topological_sort()

    def test_get_ready_nodes(self) -> None:
        dag = DAG()
        dag.add_node(DAGNode(id="a"))
        dag.add_node(DAGNode(id="b", dependencies=["a"]))
        dag.add_node(DAGNode(id="c", dependencies=["a"]))

        ready = dag.get_ready_nodes(set())
        assert len(ready) == 1
        assert ready[0].id == "a"

        ready = dag.get_ready_nodes({"a"})
        assert len(ready) == 2
        ids = {n.id for n in ready}
        assert ids == {"b", "c"}

    def test_validate_valid(self) -> None:
        dag = DAG()
        dag.add_node(DAGNode(id="a"))
        dag.add_node(DAGNode(id="b", dependencies=["a"], node_type=NodeType.TERMINAL))
        errors = dag.validate()
        assert errors == []

    def test_validate_missing_dependency(self) -> None:
        dag = DAG()
        dag.add_node(DAGNode(id="a", dependencies=["x"]))
        dag.add_node(DAGNode(id="b", node_type=NodeType.TERMINAL))
        errors = dag.validate()
        assert any("not found" in e for e in errors)

    def test_validate_no_terminal(self) -> None:
        dag = DAG()
        dag.add_node(DAGNode(id="a"))
        dag.add_node(DAGNode(id="b", dependencies=["a"]))
        errors = dag.validate()
        assert any("terminal" in e.lower() for e in errors)

    def test_validate_cycle(self) -> None:
        dag = DAG()
        dag.add_node(DAGNode(id="a", dependencies=["b"], node_type=NodeType.TERMINAL))
        dag.add_node(DAGNode(id="b", dependencies=["a"]))
        errors = dag.validate()
        assert any("cycle" in e.lower() for e in errors)

    def test_node_types(self) -> None:
        dag = DAG()
        dag.add_node(DAGNode(id="step1", node_type=NodeType.AGENT_STEP, agent_name="dev"))
        dag.add_node(DAGNode(id="gate", node_type=NodeType.APPROVAL_GATE, dependencies=["step1"]))
        dag.add_node(DAGNode(id="merge", node_type=NodeType.MERGE, dependencies=["gate"]))
        dag.add_node(DAGNode(id="end", node_type=NodeType.TERMINAL, dependencies=["merge"]))

        order = dag.topological_sort()
        assert len(order) == 4
