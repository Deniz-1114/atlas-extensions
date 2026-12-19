"""Actionable, machine-readable errors returned by the helper CLI."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class AtlasExtensionError(Exception):
    code: str
    message: str
    details: dict[str, Any] = field(default_factory=dict)

    def __str__(self) -> str:
        return f"{self.code}: {self.message}"

    def as_dict(self) -> dict[str, Any]:
        return {"code": self.code, "message": self.message, "details": self.details}


def fail(code: str, message: str, **details: Any) -> None:
    raise AtlasExtensionError(code, message, details)
