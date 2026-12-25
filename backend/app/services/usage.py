"""Record provider usage per report attempt, including rejected model responses."""

from app.config import Settings
from app.schemas.reports import ModelUsage


def estimate(settings: Settings, metadata: dict) -> ModelUsage | None:
    if not isinstance(metadata, dict):
        return None
    prompt = metadata.get("promptTokenCount")
    candidates = metadata.get("candidatesTokenCount")
    thoughts = metadata.get("thoughtsTokenCount", 0)
    if any(type(n) is not int or n < 0 for n in (prompt, candidates, thoughts)):
        return None
    output = candidates + thoughts
    input_rate = settings.report_input_usd_per_million
    output_rate = settings.report_output_usd_per_million
    cost = None
    if input_rate is not None and output_rate is not None:
        cost = (prompt * input_rate + output * output_rate) / 1_000_000
    return ModelUsage(input_tokens=prompt, output_tokens=output, estimated_cost_usd=cost)


def total_usage(attempts: int, records: list[dict] | None) -> ModelUsage | None:
    # An interrupted request or a timeout can leave billable usage unknown.
    if not attempts or not records or len(records) != attempts:
        return None
    usage = [ModelUsage.model_validate(row) for row in records]
    costs = [item.estimated_cost_usd for item in usage if item.estimated_cost_usd is not None]
    return ModelUsage(
        input_tokens=sum(item.input_tokens for item in usage),
        output_tokens=sum(item.output_tokens for item in usage),
        estimated_cost_usd=sum(costs) if len(costs) == attempts else None,
    )
