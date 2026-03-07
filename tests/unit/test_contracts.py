"""Tests for contract validation."""

from pathlib import Path

from libs.registry.contracts import ContractValidator

EXAMPLES_DIR = Path(__file__).parent.parent.parent / "docs" / "examples"


class TestContractValidator:
    def setup_method(self) -> None:
        self.validator = ContractValidator()

    def test_valid_input(self) -> None:
        errors = self.validator.validate_input(
            EXAMPLES_DIR / "developer",
            {"task": "Write hello world", "language": "python"},
        )
        assert errors == []

    def test_invalid_input_missing_required(self) -> None:
        errors = self.validator.validate_input(
            EXAMPLES_DIR / "developer",
            {"language": "python"},
        )
        assert len(errors) == 1
        assert "task" in errors[0].lower() or "required" in errors[0].lower()

    def test_invalid_input_bad_enum(self) -> None:
        errors = self.validator.validate_input(
            EXAMPLES_DIR / "developer",
            {"task": "Write code", "language": "cobol"},
        )
        assert len(errors) == 1

    def test_valid_output(self) -> None:
        errors = self.validator.validate_output(
            EXAMPLES_DIR / "developer",
            {"content": "print('hello')"},
        )
        assert errors == []

    def test_invalid_output_empty_content(self) -> None:
        errors = self.validator.validate_output(
            EXAMPLES_DIR / "developer",
            {"content": ""},
        )
        assert len(errors) == 1

    def test_no_contract_accepts_anything(self) -> None:
        errors = self.validator.validate_input(
            EXAMPLES_DIR / "reviewer",
            {"arbitrary": "data"},
        )
        assert errors == []

    def test_no_contract_dir(self, tmp_path: Path) -> None:
        errors = self.validator.validate_input(tmp_path, {"foo": "bar"})
        assert errors == []
