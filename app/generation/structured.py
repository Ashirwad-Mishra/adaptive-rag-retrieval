"""Strict JSON and usage metadata for the existing text-provider interface."""

import json
from dataclasses import dataclass, replace
from math import ceil

from app.generation.base import LLMProvider


@dataclass(frozen=True)
class ProviderCall:
    provider: str
    model: str | None
    attempted: bool
    estimated_input_tokens: int
    estimated_output_tokens: int | None = None
    measured_input_tokens: int | None = None
    measured_output_tokens: int | None = None


def estimate_tokens(text: str) -> int:
    """Approximate tokens by character count, independent of vendor tokenizers."""
    return ceil(len(text) / 4)


def call(provider: LLMProvider, prompt: str) -> tuple[str | None, ProviderCall, str | None]:
    measurement = ProviderCall(type(provider).__name__, None, False, estimate_tokens(prompt))
    try:
        measurement = replace(measurement, model=provider.model_name(), attempted=True)
        result = provider.generate(prompt)
    except Exception as error:
        # Vendor SDKs use different exception bases. Do not retain their messages.
        timeout_types = {"Timeout", "TimeoutException", "APITimeoutError", "DeadlineExceeded"}
        timed_out = isinstance(error, TimeoutError) or any(
            kind.__name__ in timeout_types for kind in type(error).__mro__
        )
        return None, measurement, "provider_timeout" if timed_out else "provider_failure"
    if not isinstance(result, str):
        return None, measurement, "non_text_provider_response"
    return result, replace(measurement, estimated_output_tokens=estimate_tokens(result)), None


def structured_object(text: str, keys: set[str]) -> dict:
    def pairs(items: list[tuple[str, object]]) -> dict:
        value = dict(items)
        if len(value) != len(items):
            raise ValueError("Duplicate JSON field")
        return value

    def reject_constant(value: str) -> None:
        raise ValueError("Non-finite JSON constant")

    try:
        value = json.loads(text, object_pairs_hook=pairs, parse_constant=reject_constant)
    except (ValueError, RecursionError) as error:
        raise ValueError("Response must be one strict JSON object") from error
    if not isinstance(value, dict) or set(value) != keys:
        raise ValueError("Unexpected or missing response fields")
    return value


def text_list(value: object) -> tuple[str, ...]:
    if not isinstance(value, list) or any(not isinstance(item, str) or not item.strip() for item in value):
        raise ValueError("Expected a list of nonempty strings")
    normalized = tuple(item.strip() for item in value)
    if len(set(normalized)) != len(normalized):
        raise ValueError("Duplicate list entry")
    return normalized
