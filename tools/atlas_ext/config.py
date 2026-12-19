"""Atomic, non-shell configuration helpers."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Mapping

from .errors import fail
from .paths import atomic_write, resolve_path_template, validate_roots

_ENV_NAME = re.compile(r"^[A-Z_][A-Z0-9_]*$")


def render_configuration(values: Mapping[str, str], roots: Mapping[str, Path], *, secret_names: set[str] | None = None) -> dict[str, str]:
    from .paths import render_string

    secret_names = secret_names or set()
    rendered: dict[str, str] = {}
    for name, value in values.items():
        if not _ENV_NAME.fullmatch(name):
            fail("INVALID_ENVIRONMENT", "Invalid environment variable name", name=name)
        if name in secret_names:
            fail("SECRET_IN_CONFIG", "Secrets must be injected by the Starter in memory, never written to configuration", name=name)
        if "\x00" in value or "\r" in value or "\n" in value:
            fail("UNSAFE_VALUE", "Configuration values cannot contain NUL or newlines", name=name)
        rendered[name] = render_string(value, roots, label=f"environment {name}")
    return rendered


def environment_config_bytes(action: Mapping[str, Any], manifest: Mapping[str, Any], roots: Mapping[str, Path]) -> tuple[Path, bytes]:
    roots = validate_roots(roots)
    path = resolve_path_template(str(action["path"]), roots, label="configuration path")
    if path.suffix != ".json":
        fail("UNSAFE_PATH", "Environment configuration must be an atomic JSON file, not a shell env file")
    values = render_configuration(
        action["values"], roots, secret_names=set(manifest["environment"]["secrets"])
    )
    payload = {
        "schemaVersion": 1,
        "extensionId": manifest["id"],
        "extensionVersion": manifest["version"],
        "format": "starter-environment-json-v1",
        "values": values,
    }
    data = (json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
    return path, data


def write_environment_config(action: Mapping[str, Any], manifest: Mapping[str, Any], roots: Mapping[str, Path]) -> Path:
    path, data = environment_config_bytes(action, manifest, roots)
    atomic_write(path, data, mode=0o600)
    return path
