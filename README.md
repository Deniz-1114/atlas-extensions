# Atlas Extensions

Machine-readable extension metadata and fail-closed helper tools for the future **Atlas Server Launcher/Starter**. This repository is not the launcher, Atlas Server, or a process-manager UI. Atlas has no general in-process extension-loading API; the contract here describes external programs that a future Starter must explicitly install and supervise.

> **Current catalog status:** one extension, TubeHaus, is `blocked`. It is readable and schema-valid but **not installable**. No native Windows clean-machine smoke test has run. Do not substitute Docker, WSL2, or WARP and do not infer support from the separate TubeHaus Windows desktop app.

## Deliverables

- `catalog.json` — versioned machine-readable catalog with manifest SHA-256 and truthful support status.
- `schema/` — JSON Schema 2020-12 manifest and catalog schemas, version `1.0.0`, plus semantic validation.
- `extensions/tubehaus/` — blocked TubeHaus package, exact-source/dependency/artifact evidence, AGPL notices, and a proposed isolated adaptation.
- `tools/atlas_ext/` — validation, verified download/extraction, transactional install/update, atomic configuration, argv process plans, health, receipt-bound uninstall, and narrowly scoped Windows stop helpers.
- `scripts/` — catalog synchronization, repository validation, artifact recomputation, and static adaptation verification.
- `tests/` — offline unit/integration tests, including local HTTP servers and temporary installations.
- `docs/` — author and Starter guides, security/trust model, support matrix, and clean Windows smoke procedure.
- `final-report.md` — exact final local results, source identifiers, and explicit NOT RUN limitations.
- `.github/workflows/ci.yml` — Linux and Windows helper validation/tests plus verified-artifact recomputation; deliberately no TubeHaus smoke-pass job.

## Validate from a clean Python environment

Python 3.11 or newer is required. The following installs exact hashed test/build dependencies, builds the helper without resolving new dependencies, and runs the checks:

```sh
python -m venv .venv
# Activate .venv using the conventional command for your shell.
python -m pip install --require-hashes -r requirements-dev.txt
python -m pip install --no-deps --no-build-isolation .
atlas-extension --repo-root . validate
python scripts/sync_catalog.py --check
python -m unittest discover -s tests -v
```

On PowerShell, activate with `.venv\Scripts\Activate.ps1`. On POSIX shells, use `. .venv/bin/activate`. For a source-only test run without installing the package, set `PYTHONPATH=tools` (PowerShell: `$env:PYTHONPATH='tools'`).

To recompute the four TubeHaus artifacts currently marked `verified`, use an **external** cache (nothing large is written into Git):

```sh
python scripts/verify_verified_artifacts.py --cache /tmp/atlas-extension-artifacts
python scripts/verify_tubehaus_adaptation.py --source /tmp/atlas-extension-artifacts/tubehaus-source-v2-10-0.zip
```

Publisher-reported and unverified artifacts are reported as skipped, not silently promoted. The artifact script does not grant installation permission.

## Fail-closed contract

Schema validity is only the first gate. Installation additionally requires an `installable` status, exact OS/architecture support with passed evidence, reviewed compatibility claims, exact dependency pins, payload-recomputed SHA-256 for every selected artifact, reviewed package/adaptation files, two trust reviewers, and all mandatory lifecycle actions enabled. Blocked manifests are inert and fail before transport.

Program, data, cache, and log roots are explicit, separate Starter-owned directories. Catalog values never become shell command lines. Process plans use argument arrays with `shell=False`; Windows supervision must use a Starter-owned Job Object. Uninstall preserves user data unless the exact manifest-specific confirmation phrase is supplied.

See [the manifest reference](docs/manifest-schema.md), [author guide](docs/author-guide.md), [Starter integration](docs/starter-integration.md), [security model](docs/security.md), and [support matrix](docs/support-matrix.md).

## License

Original tooling, schemas, metadata, and documentation are MIT. Proposed TubeHaus modifications under `extensions/tubehaus/patches/`, and any adapted TubeHaus source, are AGPL-3.0 with the upstream license and source notices preserved. Third-party projects and future artifacts retain their own licenses. No third-party runtime binaries or Atlas Android `.aar` files are committed here.
