# Atlas Extensions

Machine-readable extension metadata and fail-closed helper tools for the future **Atlas Server Launcher/Starter**. This repository is not the launcher, Atlas Server, or a process-manager UI. Atlas has no general in-process extension-loading API; the contract describes external programs that a future Starter must explicitly install and supervise.

> **Current catalog status:** TubeHaus package `0.2.2` is `installable` **only through the repository owner’s explicit, narrow unverified opt-in**. Windows support is `unverified`, trust review is `proposed`, and clean Windows 10/11 acceptance has **not run**. Real `windows-latest` CI has executed the per-user installer, native Job Object smoke, uninstall, and data-preservation path; see [the exact scoped evidence](extensions/tubehaus/evidence/windows-ci-install-run.json). This is not a supported-release claim.

## Native Windows reduced-core opt-in

Scope is only verified CPython, the pinned TubeHaus `v2.10.0` server source with the hash-gated AGPL adaptation, and the native loopback router. SABR, FFmpeg, whisper, bgutil, yt-dlp, Deno, Caddy, and WARP helpers remain off. Do not substitute Docker, WSL2, WARP, a compatibility layer, or the separate TubeHaus desktop app.

**This executes independently unreviewed software.** Review the exact commit, manifest, adaptation, router, and `install-windows.ps1` first. Use native 64-bit Windows and a 64-bit Python 3.11+ helper interpreter on `PATH`; no administrator elevation is requested. The TubeHaus processes themselves use the pinned embedded CPython payload.

```powershell
git clone https://github.com/Deniz-1114/atlas-extensions.git
cd atlas-extensions
git checkout COMMIT_ID  # replace with the exact commit you reviewed
powershell -NoProfile -ExecutionPolicy RemoteSigned -File .\extensions\tubehaus\install-windows.ps1
```

The installer displays its unverified-software warning but does not ask for a typed acknowledgement.

Package `0.2.2` uses port `8086` after the reported `8080` bind failure. Scoped Windows CI passed on `8086`, but that is not a result from your physical machine.

Then open **http://127.0.0.1:8086** while the foreground window remains open. Press **Ctrl+C** to stop the managed Windows Job Object. For one start/health/stop cycle instead of a foreground run:

```powershell
powershell -NoProfile -ExecutionPolicy RemoteSigned -File .\extensions\tubehaus\install-windows.ps1 -SmokeOnce
```

Defaults are per-user and separate:

- Program: `%LOCALAPPDATA%\Atlas\TubeHaus\program`
- Persistent data: `%LOCALAPPDATA%\Atlas\TubeHaus\data`
- Cache: `%LOCALAPPDATA%\Atlas\TubeHaus\cache`
- Logs: `%LOCALAPPDATA%\Atlas\TubeHaus\logs`
- Helper venv: `%LOCALAPPDATA%\Atlas\TubeHausHelper`

Rerunning the installer with an existing receipt uses the transactional update path and preserves data. Scoped Windows CI passed a same-manifest update/restart and corrupt-update checksum refusal with prior bytes preserved; separate fault-injection tests cover swap rollback. See [the package guide](extensions/tubehaus/README.md) for uninstall and [the clean-machine procedure](docs/smoke-tests/windows-clean-machine.md) for acceptance evidence. Real search/playback, newer-version migration, SSL certificate validation, and clean Windows 10/11 behavior remain unverified.

## Deliverables

- `catalog.json` — versioned catalog with exact manifest SHA-256 and truthful support metadata.
- `schema/` — JSON Schema 2020-12 manifest contract `1.2.0` and separate catalog contract `1.0.0`, plus semantic validation.
- `extensions/tubehaus/` — reduced-core package, exact-source/dependency/artifact evidence, AGPL notices, hash-gated adaptation, router, and Windows installer.
- `tools/atlas_ext/` — validation, verified download/extraction, transactional install/update/rollback, atomic configuration, argv plans, health, receipt-bound uninstall, and a narrow native Windows foreground Job Object runner.
- `scripts/` — catalog synchronization, repository validation, artifact recomputation, and adaptation verification.
- `tests/` — offline unit/integration tests, including local HTTP servers and temporary installations.
- `docs/` — author and Starter guides, security/trust model, support matrix, and clean Windows acceptance procedure.
- `final-report.md` — current results and explicit NOT RUN limitations.
- `.github/workflows/ci.yml` — Linux/Windows helper tests, artifact recomputation, real embedded-runtime process smoke, and the actual per-user Windows installer path.

## Validate from a clean Python environment

Python 3.11 or newer is required. These commands install exact hashed test/build dependencies, build the helper without dependency resolution, and run the checks:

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

To recompute the TubeHaus artifacts currently marked `verified`, use an **external** cache (nothing large is written into Git):

```sh
python scripts/verify_verified_artifacts.py --cache /tmp/atlas-extension-artifacts
python scripts/verify_tubehaus_adaptation.py --source /tmp/atlas-extension-artifacts/tubehaus-source-v2-10-0.zip
```

Publisher-reported and unverified artifacts are reported as skipped, not silently promoted. The artifact script does not grant installation permission.

## Fail-closed contract

The normal reviewed path requires `installable` status, exact supported/passed target evidence, reviewed compatibility and package/adaptation files, exact dependency pins, payload-recomputed SHA-256 for every selected artifact, two genuine trust reviewers, and all mandatory lifecycle actions enabled. Blocked manifests are inert and fail before transport.

The separate `unverifiedInstallation` contract is a **narrow owner-authorized exception**, currently applied only to this TubeHaus reduced core. It requires an exact acknowledgement by default; TubeHaus explicitly records the owner's later request to omit that prompt. Neither form bypasses artifact hashes, transaction safeguards, loopback restrictions, or blocked/failed-target refusals, and neither promotes support/review status. Receipts distinguish `unverified-acknowledged` from `unverified-owner-opt-in`.

Program, data, cache, and log roots are explicit, separate per-user directories. Catalog values never become shell command lines. Process plans use argument arrays with `shell=False`; Windows supervision uses a Job Object. Uninstall preserves user data unless the separate exact data-deletion phrase is supplied.

See [the manifest reference](docs/manifest-schema.md), [author guide](docs/author-guide.md), [Starter integration](docs/starter-integration.md), [security model](docs/security.md), and [support matrix](docs/support-matrix.md).

## License

Original tooling, schemas, metadata, and documentation are MIT. TubeHaus modifications under `extensions/tubehaus/patches/`, and any adapted TubeHaus source, are AGPL-3.0 with upstream license and source notices preserved. Third-party projects and artifacts retain their own licenses. No third-party runtime binaries or Atlas Android `.aar` files are committed here.
