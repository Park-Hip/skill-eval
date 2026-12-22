"""The agent's answer, reduced to the fields that the contract names."""

from __future__ import annotations

from typing import Any


def drop_extra_fields(value: Any, schema: dict[str, Any], path: str = "") -> tuple[Any, list[str]]:
    """Return the answer without unknown fields, and the paths of the fields that were dropped.

    An extra field is harmless noise: it is reported as a flag but never graded or shown to the judge.
    """
    if isinstance(value, dict) and "properties" in schema:
        kept, extra = {}, []
        for name, item in value.items():
            item_path = f"{path}.{name}" if path else name
            if name not in schema["properties"]:
                extra.append(item_path)
                continue
            kept[name], nested = drop_extra_fields(item, schema["properties"][name], item_path)
            extra += nested
        return kept, extra
    if isinstance(value, list) and "items" in schema:
        pairs = [drop_extra_fields(item, schema["items"], f"{path}[{i}]") for i, item in enumerate(value)]
        return [item for item, _ in pairs], [name for _, extra in pairs for name in extra]
    return value, []
