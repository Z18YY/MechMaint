from __future__ import annotations

from typing import Any

MASKED_VALUE = "***"


def mask_values(values: dict[str, Any]) -> dict[str, Any]:
    return {key: MASKED_VALUE if value else value for key, value in values.items()}


def restore_values(
    values: dict[str, Any], previous: dict[str, Any], *, same_destination: bool,
) -> None:
    for key, value in values.items():
        if value != MASKED_VALUE:
            continue
        if not same_destination or not previous.get(key):
            raise ValueError("Enter a new credential when changing its destination")
        values[key] = previous[key]
