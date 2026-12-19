# Final verification report

- Date: **2026-12-19**
- Verification target: working tree on `arena/119fe4fd-atlas-extensions`, branched from `7205e518ba7d83dc354234da39c764f2745e38c2`.
- Catalog manifest SHA-256: `7a9b9baae1e41fcc317a4ff244c8088a5b9c87ed948b1f1f852d72c6c0742e85`.

## Outcome

The repository now contains a versioned machine-readable catalog, JSON Schemas and semantic validation, fail-closed helper tooling, tests, CI configuration, documentation, and an evidence-backed TubeHaus audit package.

**TubeHaus remains `blocked` and not installable.** Schema validity and helper test success are not Windows support evidence. Every TubeHaus lifecycle action and process is disabled. No Docker, WSL2, or WARP substitute is included or accepted.

## Final local checks

All commands below ran from the repository root on Linux with Python **3.11.2**. A new external virtual environment, `/tmp/atlas-ext-final-venv`, was created for this final run; it did not reuse the earlier helper installation.

| Check | Observed result | Boundary |
|---|---|---|
| Hashed dependency installation | Passed: `fastjsonschema 2.22.3`, `setuptools 80.9.0`, `wheel 0.45.1` | Linux virtual environment, not a clean Windows machine. |
| Helper build/install | Passed: built and installed `atlas-extension-tools 1.0.0` with `--no-deps --no-build-isolation` | Installed code came from `site-packages`, not the source tree. |
| Installed CLI catalog validation | `ok: true`, `valid: true`, `issues: []`, `extensionCount: 1` | Validity does not grant installation permission. |
| Installed CLI manifest validation | TubeHaus `valid: true`, `status: "blocked"`, `installable: false` | Expected current state. |
| Offline helper suite | **74 tests run, 74 passed, 0 skipped**; latest `OK` in 6.972 seconds | Local Linux only; separate Ubuntu and `windows-latest` helper jobs also passed in Actions run `50474842938`. |
| Python compilation | `compileall` passed for `tools`, `scripts`, and `tests` | Does not execute TubeHaus or Windows binaries. |
| Catalog freshness | `current: true`, `extensionCount: 1` | Catalog hash matches the current manifest. |
| Repository validation | `valid: true`, `issues: []` | Includes schemas, semantic checks, local evidence, and package hashes. |
| Diff whitespace check | `git diff --check` and staged-diff checks passed for the latest changes | Does not substitute for behavioral tests. |
| Verified artifact recomputation | Four cached payloads passed size/SHA-256 recomputation and defensive extraction; five candidates were explicitly skipped | Offline cache verification; skipped payloads remain unverified. |
| Artifact evidence comparison | Fresh output matched `artifact-verification-result.json` for every verified/skipped ID, digest, size, and extraction count | Local cache paths were not copied into evidence. |
| Proposed adaptation static check | Exact before/after hashes matched and both adapted Python files compiled; fresh output matched the saved evidence | Static only; no behavior, dependency, or Windows runtime test. |
| Installed CLI negative install gate | Exit 1 with `EXTENSION_NOT_INSTALLABLE`; no program/data/cache/log root was created | Expected fail-closed behavior, not a support pass. |
| Installed CLI negative health gate | Exit 1 with `EXTENSION_NOT_INSTALLABLE` before health network access | Expected fail-closed behavior, not a support pass. |

### Commands used for the final run

```sh
python3 -m venv --clear /tmp/atlas-ext-final-venv
/tmp/atlas-ext-final-venv/bin/python -m pip install --require-hashes -r requirements-dev.txt
/tmp/atlas-ext-final-venv/bin/python -m pip install --no-deps --no-build-isolation .
/tmp/atlas-ext-final-venv/bin/atlas-extension --repo-root . validate
/tmp/atlas-ext-final-venv/bin/atlas-extension --repo-root . validate-manifest \
  --manifest extensions/tubehaus/tubehaus.manifest.json
PYTHONPATH=tools /tmp/atlas-ext-final-venv/bin/python scripts/run_tests.py -v
/tmp/atlas-ext-final-venv/bin/python scripts/sync_catalog.py --check
/tmp/atlas-ext-final-venv/bin/python scripts/validate_repository.py
/tmp/atlas-ext-final-venv/bin/python -m compileall -q tools scripts tests

# The offline form requires an already populated exact-artifact cache.
/tmp/atlas-ext-final-venv/bin/python scripts/verify_verified_artifacts.py \
  --cache /tmp/atlas-ext-verify-cache --offline
/tmp/atlas-ext-final-venv/bin/python scripts/verify_tubehaus_adaptation.py \
  --source /tmp/atlas-ext-verify-cache/tubehaus-source-v2-10-0.zip
```

The earlier unittest log is external to Git at `/tmp/atlas-ext-final-tests.log`; the latest 74-test run is at `/tmp/atlas-ext-final-doc-tests.log`. Fresh artifact/adaptation JSON and installed-CLI negative results are under `/tmp/atlas-ext-final-*` and `/tmp/atlas-ext-post-zip-*`; the durable, sanitized results are linked below.

## GitHub Actions result

[Run 50474842938](https://github.com/Deniz-1114/atlas-extensions/actions/runs/50474842938) at source commit `ebcb87637fe48c68580ff8b219fec9c2e6d05650` completed with **success** for all three jobs: Ubuntu helper validation/tests/install, `windows-latest` helper validation/tests/install, and Ubuntu artifact recomputation/static adaptation verification. The run finished at `2026-12-19T10:13:12Z`.

Fixes included step-scoped `runner.temp`, LF checkouts for pinned text hashes, visible unittest annotations, canonical Windows temp-path comparisons, exact hostile ZIP fixtures, validation of original ZIP member names before Windows normalization, and Node 24-based pinned Actions. Exact failure/run details are in [CI verification](docs/ci-verification.md).

This is not clean Windows 10/11 evidence and did not execute TubeHaus or its runtime dependencies. Subsequent documentation/evidence updates require their own normal CI run; no support status is inferred from them.

## TubeHaus audit context

- Audited upstream: TubeHaus `v2.10.0`, commit `010a16779ef8a928e3b957e5b1d2cf02e5d258ba`.
- Latest exact-tag Linux Python run: **447 tests run, `OK (skipped=3)`**—444 passed and 3 skipped. An earlier run had 443 passes, one network-affected failure, and 3 skips; both outcomes are preserved in the evidence.
- Four artifacts have independently recomputed payload hashes. Publisher-reported Python/Deno/FFmpeg/yt-dlp.exe/Caddy metadata was not promoted to payload verification.
- Proposed adaptation package SHA-256: `a56d9050e734c34c0d747fb1b31b4c23f9cc1fe7a90ae237d71d67e896ad62b7`.
- The adaptation remains `proposed`, without two-person review, runtime testing, Windows testing, or installation permission.

See [the support matrix](docs/support-matrix.md), [CI verification](docs/ci-verification.md), [source audit](extensions/tubehaus/evidence/windows-source-audit.md), [dependency audit](extensions/tubehaus/evidence/dependency-audit.md), [artifact evidence](extensions/tubehaus/evidence/artifact-verification.md), [exact-tag tests](extensions/tubehaus/evidence/test-results.md), and [adaptation result](extensions/tubehaus/evidence/adaptation-static-verification.json).

## Explicitly NOT RUN / unresolved

- GitHub Actions helper CI has passed as documented above; earlier failed runs are retained and diagnosed in [CI verification](docs/ci-verification.md). A fresh run is still required for the final documentation/evidence commit and for `main` after merge.
- No TubeHaus execution on native Windows, clean-machine installation, or Windows 10/11 smoke test has occurred. The passing `windows-latest` job tested only the Atlas helper.
- No native TubeHaus server search/real-playback smoke test, restart, update/rollback, uninstall, data-preservation test, or real future Starter/Job Object integration test has occurred.
- No runtime verification of the large Python, Deno, FFmpeg, yt-dlp.exe, or Caddy executable payloads has occurred; several still lack payload-derived hashes.
- No real Deno/SABR/BotGuard, JavaScript/EJS, FFmpeg, whisper.cpp/model, bgutil token-generation, or Caddy routing integration test has occurred.
- Reduced-core/direct-egress feasibility remains unverified. Transitive dependencies are not a complete reproducible set.
- The proposed adaptation is incomplete: it does not cover `saved.py` cleanup, POSIX `PATH` edits, by-name FFmpeg lookup, EJS permissions, or all optional-route disable gates. It has not been behaviorally tested or independently reviewed.
- Required independent artifact/adaptation reviews and real clean Windows 10 and Windows 11 results have not completed.

The clean Windows procedure remains at [docs/smoke-tests/windows-clean-machine.md](docs/smoke-tests/windows-clean-machine.md), and its current result is explicitly [NOT RUN](extensions/tubehaus/evidence/windows-smoke-not-run.json). Do not change the manifest to `installable` or enable actions until the documented blockers, reviews, artifact verification, and exact-target tests are complete.
