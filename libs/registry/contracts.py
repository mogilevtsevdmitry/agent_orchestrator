"""Agent contract validation using JSON Schema."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import jsonschema


class ContractValidator:
    """Validates step inputs and outputs against agent JSON Schema contracts."""

    def validate_input(self, agent_dir: Path, data: dict[str, Any]) -> list[str]:
        """Validate input data against input.schema.json. Returns list of errors."""
        schema = self._load_schema(agent_dir, "input.schema.json")
        if schema is None:
            return []  # No contract = anything accepted
        return self._validate(data, schema)

    def validate_output(self, agent_dir: Path, data: dict[str, Any]) -> list[str]:
        """Validate output data against output.schema.json. Returns list of errors."""
        schema = self._load_schema(agent_dir, "output.schema.json")
        if schema is None:
            return []
        return self._validate(data, schema)

    @staticmethod
    def _load_schema(agent_dir: Path, filename: str) -> dict[str, Any] | None:
        schema_path = agent_dir / "contracts" / filename
        if not schema_path.exists():
            return None
        with open(schema_path) as f:
            return json.load(f)

    @staticmethod
    def _validate(data: dict[str, Any], schema: dict[str, Any]) -> list[str]:
        validator = jsonschema.Draft7Validator(schema)
        return [err.message for err in validator.iter_errors(data)]
