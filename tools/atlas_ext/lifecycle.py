"""Health, uninstall, and narrowly scoped process-stop helpers."""

from __future__ import annotations

import hmac
import http.client
import json
import os
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Mapping

from .errors import AtlasExtensionError, fail
from .paths import remove_tree, resolve_path_template, validate_roots
from .validation import load_json


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> None:
        return None


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def health_check(action: Mapping[str, Any]) -> dict[str, Any]:
    """Call a loopback JSON health endpoint with no redirects and a byte limit."""
    url = str(action["url"])
    try:
        parsed = urllib.parse.urlsplit(url)
        _ = parsed.port
    except ValueError as error:
        fail("UNSAFE_URL", "Malformed health-check URL", error=str(error))
    if parsed.scheme not in {"http", "https"} or (parsed.hostname or "").lower() not in {"127.0.0.1", "localhost", "::1"}:
        fail("UNSAFE_URL", "Health checks are restricted to loopback HTTP(S)")
    if parsed.username or parsed.password or parsed.fragment:
        fail("UNSAFE_URL", "Health-check URL contains credentials or a fragment")
    limit = int(action["maxResponseBytes"])
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "Atlas-Extensions-Health/1.0", "Accept": "application/json"})
        with urllib.request.build_opener(_NoRedirect()).open(request, timeout=int(action["timeoutMs"]) / 1000) as response:
            if response.status != 200:
                fail("HEALTH_CHECK_FAILED", "Health endpoint returned a non-200 status", status=response.status)
            body = response.read(limit + 1)
    except AtlasExtensionError:
        raise
    except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as error:
        fail("HEALTH_CHECK_FAILED", "Health endpoint is unreachable; check the service log and port", error=str(error))
    if len(body) > limit:
        fail("HEALTH_CHECK_FAILED", "Health response exceeded maxResponseBytes", limit=limit)
    try:
        document = json.loads(
            body.decode("utf-8"), object_pairs_hook=_unique_object,
            parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)),
        )
    except (UnicodeError, ValueError) as error:
        fail("HEALTH_CHECK_FAILED", "Health endpoint did not return strict JSON", error=str(error))
    actual: Any = document
    for part in str(action["expect"]["field"]).split("."):
        if not isinstance(actual, dict) or part not in actual:
            fail("HEALTH_CHECK_FAILED", "Health response is missing the expected field", field=action["expect"]["field"])
        actual = actual[part]
    if actual != action["expect"]["equals"]:
        fail("HEALTH_CHECK_FAILED", "Health response value did not match", field=action["expect"]["field"], expected=action["expect"]["equals"], actual=actual)
    return {"ok": True, "field": action["expect"]["field"], "value": actual}


def uninstall_program(
    manifest: Mapping[str, Any],
    roots: Mapping[str, Path],
    *,
    delete_data: bool = False,
    confirmation: str | None = None,
) -> dict[str, Any]:
    """Remove a receipt-bound program; preserve all persistent roots by default.

    A new blocked manifest can still be used to remove an older receipt-bound
    installation. No receipt means no recursive deletion.
    """
    roots = validate_roots(roots)
    removal = manifest["actions"]["uninstall"]["dataRemoval"]
    if delete_data:
        expected = str(removal["confirmationPhrase"])
        if confirmation is None or not hmac.compare_digest(confirmation, expected):
            fail(
                "CONFIRMATION_REQUIRED",
                "Data deletion requires the exact explicit confirmation phrase; no files were removed",
                requiredPhrase=expected,
            )
    program = roots["program"]
    receipt_path = program / "atlas-extension-receipt.json"
    if not receipt_path.is_file() or receipt_path.is_symlink():
        fail("RECEIPT_REQUIRED", "Refusing uninstall without a genuine installation receipt; no files were removed")
    receipt = load_json(receipt_path)
    if receipt.get("format") != "atlas-extension-receipt-v1" or receipt.get("id") != manifest["id"]:
        fail("RECEIPT_MISMATCH", "Installation receipt does not match this extension; no files were removed")
    targets = [resolve_path_template(value, roots, label="uninstall data path") for value in removal["paths"]] if delete_data else []

    remove_tree(program, allowed_parent=program.parent)
    removed_data: list[str] = []
    for target in targets:
        if target.exists():
            remove_tree(target, allowed_parent=target.parent)
            removed_data.append(str(target))
    preserved = [str(resolve_path_template(location["path"], roots)) for location in manifest["persistence"]["locations"] if resolve_path_template(location["path"], roots).exists()]
    return {
        "ok": True,
        "id": manifest["id"],
        "removedVersion": receipt.get("version"),
        "programRemoved": True,
        "dataDeletionRequested": delete_data,
        "removedData": removed_data,
        "preservedPaths": preserved,
    }


def stop_process_tree(
    pid: int,
    *,
    platform: str | None = None,
    force: bool = False,
    timeout: float = 30,
    runner: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Stop a Starter-verified PID tree on Windows without a shell.

    Prefer the Starter-owned Job Object from actions.plan_stop. This wrapper is
    only for a PID whose identity the Starter has already verified, because PID
    reuse can otherwise terminate an unrelated process. Catalog strings are never
    accepted as PIDs or commands.
    """
    platform = platform or os.name
    if platform != "nt":
        fail("PLATFORM_UNSUPPORTED", "stop_process_tree is only available on native Windows")
    if type(pid) is not int or pid <= 0:
        fail("INVALID_PID", "PID must be a positive integer verified by the Starter")
    command = ["taskkill", "/PID", str(pid), "/T"] + (["/F"] if force else [])
    runner = runner or subprocess.run
    try:
        result = runner(command, shell=False, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.SubprocessError) as error:
        fail("PROCESS_STOP_FAILED", "Unable to stop the verified process tree", error=str(error))
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "unknown taskkill error")[-500:]
        fail("PROCESS_STOP_FAILED", "taskkill failed; inspect the Starter process log", detail=detail, returncode=result.returncode)
    return {"ok": True, "pid": pid, "force": force, "shell": False}
