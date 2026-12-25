import pytest

from app.supervisor import MAX_AGENT_ATTEMPTS, _build_with_retry


class ValidOutput:
    symbol = "TEST"
    agent = "technical"
    status = "completed"

    def model_dump(self, mode):
        assert mode == "json"
        return {"status": "completed"}


def test_agent_retry_recovers_within_the_bounded_attempts():
    attempts = 0

    def flaky_builder(data):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise ValueError("temporary calculation error")
        return ValidOutput()

    output = _build_with_retry(flaky_builder, {}, "Technical")

    assert isinstance(output, ValidOutput)
    assert attempts == 2
    assert MAX_AGENT_ATTEMPTS == 2


def test_agent_retry_surfaces_error_after_attempt_limit():
    attempts = 0

    def failing_builder(data):
        nonlocal attempts
        attempts += 1
        raise ValueError("invalid input data")

    with pytest.raises(RuntimeError, match="failed after 2 attempts"):
        _build_with_retry(failing_builder, {}, "Technical")

    assert attempts == MAX_AGENT_ATTEMPTS


def test_output_contract_mismatch_is_retried_before_it_is_accepted():
    attempts = 0

    def mismatched_then_valid(data):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            output = ValidOutput()
            output.symbol = "OTHER"
            return output
        return ValidOutput()

    output = _build_with_retry(
        mismatched_then_valid,
        {"symbol": "TEST"},
        "Technical",
        ValidOutput,
        "technical",
    )

    assert output.symbol == "TEST"
    assert attempts == 2
