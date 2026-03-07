"""Tests for EventEmitter and logging setup."""

from libs.domain.enums import EventType
from libs.observability.events import EventEmitter
from libs.observability.logger import get_logger, setup_logging


class TestEventEmitter:
    def test_emit_event(self) -> None:
        emitter = EventEmitter()
        event = emitter.emit(EventType.RUN_CREATED, run_id="run-1", payload={"task": "hello"})

        assert event.event_type == EventType.RUN_CREATED
        assert event.run_id == "run-1"
        assert event.payload == {"task": "hello"}
        assert event.correlation_id == emitter.correlation_id
        assert event.timestamp is not None

    def test_events_accumulated(self) -> None:
        emitter = EventEmitter()
        emitter.emit(EventType.RUN_CREATED, run_id="run-1")
        emitter.emit(EventType.STEP_STARTED, run_id="run-1", step_id="s1")
        emitter.emit(EventType.STEP_COMPLETED, run_id="run-1", step_id="s1")

        assert len(emitter.events) == 3

    def test_correlation_id_shared(self) -> None:
        emitter = EventEmitter(correlation_id="test-corr")
        emitter.emit(EventType.RUN_CREATED, run_id="r1")
        emitter.emit(EventType.STEP_STARTED, run_id="r1", step_id="s1")

        for event in emitter.events:
            assert event.correlation_id == "test-corr"

    def test_clear_events(self) -> None:
        emitter = EventEmitter()
        emitter.emit(EventType.RUN_CREATED, run_id="r1")
        assert len(emitter.events) == 1

        emitter.clear()
        assert len(emitter.events) == 0

    def test_events_returns_copy(self) -> None:
        emitter = EventEmitter()
        emitter.emit(EventType.RUN_CREATED, run_id="r1")
        events = emitter.events
        events.clear()
        assert len(emitter.events) == 1  # original not affected

    def test_emit_without_optional_fields(self) -> None:
        emitter = EventEmitter()
        event = emitter.emit(EventType.RUN_CREATED)
        assert event.run_id is None
        assert event.step_id is None
        assert event.payload == {}


class TestLogging:
    def test_setup_logging_json(self) -> None:
        setup_logging(json_output=True)
        logger = get_logger("test")
        assert logger is not None

    def test_setup_logging_console(self) -> None:
        setup_logging(json_output=False)
        logger = get_logger("test")
        assert logger is not None
