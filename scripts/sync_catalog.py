#!/usr/bin/env python3
"""Generate catalog entries from manifests, or check that the catalog is current."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "tools"))

from atlas_ext.artifacts import sha256_file  # noqa: E402
from atlas_ext.errors import AtlasExtensionError, fail  # noqa: E402
from atlas_ext.paths import atomic_write  # noqa: E402
from atlas_ext.validation import load_json, load_schemas, validate_catalog, validate_manifest  # noqa: E402


def entries_for(repo: Path, manifest_schema: dict) -> list[dict]:
    entries: list[dict] = []
    for path in sorted((repo / "extensions").glob("*/*.manifest.json")):
        manifest = load_json(path)
        issues = validate_manifest(manifest, manifest_path=path, schema=manifest_schema, check_local_files=True)
        if issues:
            fail("VALIDATION_FAILED", "Cannot catalog an invalid manifest", manifest=str(path), issues=issues)
        entries.append({
            "id": manifest["id"],
            "name": manifest["name"],
            "version": manifest["version"],
            "description": manifest["description"],
            "manifest": path.relative_to(repo).as_posix(),
            "manifestSha256": sha256_file(path),
            "status": manifest["status"],
            "platforms": [
                {key: platform[key] for key in ("os", "architecture", "support", "verification")}
                for platform in manifest["platforms"]
            ],
            "projectUrl": manifest["upstream"]["url"],
        })
    return entries


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fail if entries/hashes differ; do not write")
    arguments = parser.parse_args()
    try:
        repo = REPO_ROOT.resolve()
        manifest_schema, catalog_schema = load_schemas(repo)
        catalog_path = repo / "catalog.json"
        previous = load_json(catalog_path) if catalog_path.exists() else {}
        entries = entries_for(repo, manifest_schema)
        if arguments.check:
            if previous.get("extensions") != entries:
                fail("CATALOG_STALE", "Catalog entries or manifest hashes are stale; run scripts/sync_catalog.py")
            print(json.dumps({"ok": True, "current": True, "extensionCount": len(entries)}, indent=2))
            return 0
        changed = previous.get("extensions") != entries
        version = int(previous.get("catalogVersion", 0)) + (1 if changed and previous else 0)
        catalog = {
            "schemaVersion": "1.0.0",
            "catalogVersion": max(1, version),
            "updatedAt": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            "extensions": entries,
        }
        issues = validate_catalog(
            catalog, repo_root=repo, catalog_schema=catalog_schema,
            manifest_schema=manifest_schema, check_local_files=True,
        )
        if issues:
            fail("VALIDATION_FAILED", "Generated catalog is invalid", issues=issues)
        data = (json.dumps(catalog, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        atomic_write(catalog_path, data, mode=0o644)
        print(json.dumps({"ok": True, "written": str(catalog_path), "extensionCount": len(entries), "changed": changed}, indent=2))
        return 0
    except AtlasExtensionError as error:
        print(json.dumps({"ok": False, "error": error.as_dict()}, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
