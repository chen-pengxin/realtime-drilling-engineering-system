"""Deterministic connector quality metrics shared by transport adapters."""
from __future__ import annotations

from datetime import datetime, timezone
import math
from typing import Any, Iterable, Mapping


def parse_timestamp(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        result = value
    else:
        text = str(value).strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            result = datetime.fromisoformat(text)
        except ValueError:
            return None
    if result.tzinfo is None:
        result = result.replace(tzinfo=timezone.utc)
    return result.astimezone(timezone.utc)


def percentile(values: Iterable[float], probability: float) -> float | None:
    if not 0 <= probability <= 1:
        raise ValueError("probability must be between 0 and 1")
    ordered = sorted(float(value) for value in values if math.isfinite(float(value)))
    if not ordered:
        return None
    index = max(0, min(len(ordered) - 1, math.ceil(probability * len(ordered)) - 1))
    return ordered[index]


def ratios(
    received: int,
    *,
    parsed: int = 0,
    acknowledged: int = 0,
    missing: int = 0,
) -> dict[str, float | None]:
    received_count = max(0, int(received))
    denominator = received_count + max(0, int(missing))
    if denominator == 0:
        return {"completeness_ratio": None, "parse_success_ratio": None}
    return {
        "completeness_ratio": min(1.0, max(0.0, int(acknowledged) / denominator)),
        # Missing sequence numbers are a transport completeness issue. They
        # are not parser input and must not lower the parser success ratio.
        "parse_success_ratio": None if received_count == 0 else min(1.0, max(0.0, int(parsed) / received_count)),
    }


def max_source_skew_ms(records: Iterable[Mapping[str, Any]]) -> float | None:
    stamps = [parse_timestamp(row.get("timestamp")) for row in records]
    stamps = [stamp for stamp in stamps if stamp is not None]
    if len(stamps) < 2:
        return None
    return (max(stamps) - min(stamps)).total_seconds() * 1000.0
