"""Execution engine exceptions."""


class InvalidTransitionError(Exception):
    """Raised when a state transition is not allowed."""

    def __init__(self, entity: str, current: str, target: str) -> None:
        self.entity = entity
        self.current = current
        self.target = target
        super().__init__(f"{entity}: transition {current} → {target} is not allowed")


class DependencyNotMetError(Exception):
    """Raised when step dependencies are not yet completed."""

    def __init__(self, step_id: str, unmet: list[str]) -> None:
        self.step_id = step_id
        self.unmet = unmet
        super().__init__(f"Step {step_id}: unmet dependencies: {unmet}")
