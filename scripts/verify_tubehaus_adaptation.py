#!/usr/bin/env python3
"""Apply TubeHaus hash-gated adaptations to a verified source copy and compile them.

This is static verification only. It never executes the adapted server and is not
Windows or runtime evidence.
"""

from __future__ import annotations

import argparse
import json
import py_compile
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "tools"))

from atlas_ext.artifacts import extract_archive, verify_file  # noqa: E402
from atlas_ext.errors import AtlasExtensionError, fail  # noqa: E402
from atlas_ext.install import apply_source_adaptation  # noqa: E402
from atlas_ext.validation import load_json, load_schemas, validate_manifest  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="External cached TubeHaus source ZIP")
    parser.add_argument("--manifest", type=Path, default=REPO_ROOT / "extensions" / "tubehaus" / "tubehaus.manifest.json")
    arguments = parser.parse_args()
    try:
        repo = REPO_ROOT.resolve()
        source = arguments.source.expanduser().resolve(strict=True)
        if source == repo or repo in source.parents:
            fail("SOURCE_INSIDE_REPOSITORY", "Use an external source cache; do not commit binary artifacts")
        manifest_path = arguments.manifest.resolve()
        manifest_schema, _ = load_schemas(repo)
        manifest = load_json(manifest_path)
        issues = validate_manifest(manifest, manifest_path=manifest_path, schema=manifest_schema, check_local_files=True)
        if issues:
            fail("VALIDATION_FAILED", "Manifest is invalid", issues=issues)
        artifact = next(item for item in manifest["artifacts"] if item["id"] == "tubehaus-source-v2-10-0")
        source_receipt = verify_file(source, artifact)
        packages = {item["id"]: item for item in manifest["packageFiles"]}
        results: list[dict] = []
        with tempfile.TemporaryDirectory(prefix="tubehaus-adaptation-", dir=source.parent) as temporary:
            temporary_path = Path(temporary)
            program = temporary_path / "program"
            extract_archive(artifact, source, program)
            compiled = temporary_path / "compiled"
            compiled.mkdir()
            for index, adaptation in enumerate(manifest["adaptations"]):
                package = packages[adaptation["packageFileId"]]
                adaptation_path = manifest_path.parent / package["path"]
                targets = apply_source_adaptation(
                    adaptation_path,
                    program,
                    expected_id=adaptation["id"],
                    upstream_commit=manifest["upstream"]["commit"],
                )
                for target_index, target in enumerate(targets):
                    path = program / target["path"]
                    if path.suffix == ".py":
                        py_compile.compile(
                            str(path), cfile=str(compiled / f"{index}-{target_index}.pyc"), doraise=True,
                        )
                        target["pythonCompilation"] = "passed"
                results.append({
                    "id": adaptation["id"],
                    "status": adaptation["status"],
                    "targets": targets,
                })
        print(json.dumps({
            "ok": True,
            "verification": "static-hash-application-and-python-compilation-passed",
            "source": source_receipt,
            "adaptations": results,
            "runtimeTested": False,
            "windowsTested": False,
            "installationPermissionGranted": False,
            "note": "Temporary adapted sources were removed. This does not test behavior, dependencies, or Windows compatibility.",
        }, indent=2))
        return 0
    except (AtlasExtensionError, py_compile.PyCompileError) as error:
        if isinstance(error, AtlasExtensionError):
            payload = error.as_dict()
        else:
            payload = {"code": "ADAPTED_COMPILE_FAILED", "message": str(error), "details": {}}
        print(json.dumps({"ok": False, "error": payload}, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
