import json
from pathlib import Path

import pytest
from pydantic import TypeAdapter, ValidationError

from app.schemas.agents import AgentResult

EXAMPLES = json.loads((Path(__file__).parent / "fixtures/agent_results.json").read_text())
adapter = TypeAdapter(AgentResult)


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda row: row["agent"])
def test_result_round_trip(example):
    result = adapter.validate_python(example)
    assert adapter.validate_json(result.model_dump_json()) == result


@pytest.mark.parametrize("changes", [
    {"agent": "unknown"},
    {"status": "partial", "limitations": []},
    {"status": "success", "sources": []},
    {"ratios": {"roe": float("nan")}},
])
def test_invalid_contract(changes):
    with pytest.raises(ValidationError):
        adapter.validate_python(EXAMPLES[0] | changes)
