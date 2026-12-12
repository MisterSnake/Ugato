"""Building the nested configuration dataclasses from JSON."""

import dataclasses
import typing
from typing import Any


def from_dict[T](cls: type[T], data: dict[str, Any]) -> T:
    """An instance of the dataclass `cls`; absent fields keep their defaults,
    nested dataclasses come from nested objects and lists become tuples."""
    hints = typing.get_type_hints(cls)
    known = {field.name for field in dataclasses.fields(cls)}
    unknown = set(data) - known
    if unknown:
        raise ValueError(f"unknown {cls.__name__} settings: {sorted(unknown)}")
    values = {}
    for name, value in data.items():
        kind = hints[name]
        if dataclasses.is_dataclass(kind) and isinstance(value, dict):
            values[name] = from_dict(kind, value)
        else:
            values[name] = _tuples(value)
    return cls(**values)


def override[T](config: T, data: dict[str, Any]) -> T:
    """`config` with the settings in `data` changed, at any depth; the other
    settings keep their values."""
    known = {field.name for field in dataclasses.fields(config)}
    unknown = set(data) - known
    if unknown:
        raise ValueError(f"unknown {type(config).__name__} settings: {sorted(unknown)}")
    values = {}
    for name, value in data.items():
        current = getattr(config, name)
        if dataclasses.is_dataclass(current) and isinstance(value, dict):
            values[name] = override(current, value)
        else:
            values[name] = _tuples(value)
    return dataclasses.replace(config, **values)


def _tuples(value: Any) -> Any:
    if isinstance(value, list):
        return tuple(_tuples(item) for item in value)
    return value
