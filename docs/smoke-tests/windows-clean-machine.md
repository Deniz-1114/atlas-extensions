# Clean Windows 10/11 x64 smoke-test procedure

## Current expected result: clean Windows 10/11 NOT RUN; unverified opt-in authorized

No step below has been executed on a clean Windows 10 or Windows 11 machine for the current TubeHaus package `0.3.0`. Upstream still reports `VERSION = "2.10.0"`; this is not the separate app-v3.0.0 desktop release. The repository owner freshly authorized a narrow per-user opt-in and retained its no-typed-acknowledgement policy for these exact bytes, so the package is `installable` but remains `unverified` / `not-run` with trust review `proposed`. Real `windows-latest` CI executed the actual PowerShell installer, receipt checks, native Job Object smoke, uninstall, and data preservation for historical package `0.2.2` / v2.10.0 and, separately, for current package `0.3.0` in run `50540591312` at exact candidate commit `e89a8a3fcf44c10d2c524717b8556d4f27233567`. See `extensions/tubehaus/evidence/windows-ci-install-run.json` (historical, `appliesToCurrentPackage: false`) and `windows-ci-main-41edb3d.json` (current scoped receipt). Any later HEAD requires separate identified evidence. Neither scoped CI result is clean-machine evidence or may change `windows-smoke-not-run.json` to passed by itself.

The current 15-target/53-replacement adaptation and native router have exact-source static/hermetic Linux results: 21 reduced-core tests, 16 router tests, 7 loopback checks, and 10 real-process checks passed. The process attempts cover clean state and a non-secret preserved-config fixture on external Linux Python; they are not Windows or migration acceptance. Historical Windows CI smoke is separately identified and does not transfer. Current-payload scoped CI passed in run `50540591312` at exact candidate commit `e89a8a3fcf44c10d2c524717b8556d4f27233567`, but that is not clean-target acceptance and any later HEAD requires separate identified evidence. The new source size/SHA-256/defensive extraction and exact-commit comparison passed. The unchanged CPython pin retains its earlier evidence; the broader **local** all-artifact recompute attempt failed on a CPython release-asset TLS EOF and is not represented as a local pass, while the separate identified CI artifact-recompute job `155947611255` passed. The current scoped run passed a same-manifest update/restart and corrupt-update checksum refusal with prior bytes preserved; separate fault-injection tests cover only synthetic swap rollback. Real search/playback, newer-version migration, SSL certificate validation, independent review, and every clean Windows 10/11 acceptance step remain unrun. Optional helpers stay disabled in the approved configuration; manually enabling them is outside the opt-in.

Starter compatibility requires a real future Starter with its own Job Object integration. This repository provides a narrow foreground runner, not that Starter. Do not substitute Docker, WSL2, WARP, a compatibility layer, the TubeHaus desktop app, or an unreviewed manual command sequence.

## Evidence rules

Run the full procedure independently on clean Windows 10 x64 and Windows 11 x64 virtual or physical machines. Record Windows edition/build, CPU architecture, exact repository commit, manifest SHA-256, helper/dependency versions, artifact-verification output, tester, timestamps, and redacted logs. Use a snapshot before each run.

Mark `passed` only when every required step actually ran on that exact target, every selected artifact was `verified`, the exact manifest had two trust reviews, and no blocker remained. Attach the result under the extension's `evidence/` directory and update the manifest/catalog only afterward. CI unit tests, Linux upstream tests, publisher claims, and another Windows version are not substitutes.

## A. Machine and helper setup

1. Start from a clean snapshot with no Atlas extension files, Docker, WSL2, Cloudflare WARP, TubeHaus server, or leftover Atlas roots. Use a standard per-user account; do not elevate unless the reviewed manifest explicitly requires it.
2. Record `Get-ComputerInfo`, `Get-CimInstance Win32_ComputerSystem`, and the actual OS build/architecture. Confirm Docker/WSL/WARP are absent rather than installing them for the test.
3. Install a verified Python 3.12 x64 helper runtime and record its installer hash. Clone the exact repository commit; record `git rev-parse HEAD` and the manifest hash. Do not use a moving branch for final evidence.
4. Create a virtual environment, install exact hashed requirements, build/install the helper without dependency resolution, and run:

   ```powershell
   python -m pip install --require-hashes -r requirements-dev.txt
   python -m pip install --no-deps --no-build-isolation .
   atlas-extension --repo-root . validate
   python scripts/sync_catalog.py --check
   python -m unittest discover -s tests -v
   ```

5. Use an artifact cache outside the repository, then run:

   ```powershell
   python scripts/verify_verified_artifacts.py --cache "$env:USERPROFILE\AtlasArtifactCache"
   python scripts/verify_tubehaus_adaptation.py --source "$env:USERPROFILE\AtlasArtifactCache\tubehaus-source-main-41edb3d.zip" --runtime-tests
   ```

   Save the JSON output. For the current manifest, five artifacts are marked verified and four publisher-reported/unverified optional candidates should be explicitly skipped. Every download and extraction must actually complete; any failure or skipped artifact selected by an enabled transaction blocks the test. The broader local full-recompute attempt did not complete because CPython download failed; the separate identified CI artifact-recompute job later passed, but neither fact executes this clean-machine procedure. This procedure remains unrun rather than presumed passed. Any skipped artifact selected by a future enabled transaction blocks the test.

## B. Policy and fail-closed negative tests (safe to run now)

Parse the exact TubeHaus manifest and require `unverifiedInstallation.enabled: true`, `acknowledgementRequired: false`, and no `confirmationPhrase`. Run `validate-manifest` and require `unverifiedAcknowledgementRequired: false`. Do **not** repeat the obsolete missing/wrong-phrase negative tests against this package: no phrase is now valid and an install command may proceed to verified transport.

Use new, separate roots under `$env:LOCALAPPDATA\AtlasSmoke`. In a disposable copy only, make the target blocked/failed or select an unverified optional artifact, then run CLI `install` without any acknowledgement argument. Require the applicable `PLATFORM_NOT_VERIFIED` or `DEPENDENCY_NOT_VERIFIED` error, no download transport, and no program installation. A separate corrupt-payload update must fail `CHECKSUM_MISMATCH` before swap. Record these as **negative helper tests only**; never edit the real manifest to make it pass.

The actual opt-in command is in `extensions/tubehaus/README.md`. Owner opt-in authorizes only the reduced-core unverified installation; it is not acceptance evidence and does not authorize optional helpers.

## C. Full install/configure/start/health procedure (clean acceptance remains required)

1. Create the four separate per-user roots. Place a sentinel file such as `user-sentinel.txt` in the data root and an unrelated sentinel outside all four roots. Record their hashes.
2. Run the actual `install-windows.ps1` or CLI `install` with the exact manifest and explicit Windows x64 target, without any acknowledgement argument. Require a matching `atlas-extension-receipt-v1` with `installationMode: unverified-owner-opt-in`, `platformSupport: unverified`, and `platformVerification: not-run`; verify artifact/adaptation hashes and that program files are outside data/cache/logs.
3. The installer runs `configure` transactionally. For a manual run, invoke `configure` without an acknowledgement argument. Parse the generated `starter-environment-json-v1` JSON. Confirm extension ID/version, `HT_BIND=127.0.0.1`, direct egress (`HT_YT_PROXY=''`), and WARP/rotation/SABR/yt-dlp/EJS/FFmpeg/offline-save/autosave/live-caption/read-ahead helpers off for the reduced core. Confirm router and server environment declarations match and no secret values are written. Inject any optional secrets through the Starter in memory, never through CLI arguments or files.
4. Run `plan-start` without an acknowledgement argument; inspect every argv value, cwd, and environment entry. Require `shell: false` and `windowsJobObjectRequired: true`. For helper-runner acceptance, use the narrow foreground runner and record that scope; for Starter acceptance, start through the real Starter's Job Object and record process handles/IDs and creation times. Do not call one the other or start with an unreviewed shell command.
5. Run `health` without an acknowledgement argument through the router and require the expected JSON field/value. Additionally verify TubeHaus reports `warp_proxy: false`, `warp_rotate: false`, and every reduced-core `features` value false, including `read_ahead`. Use `Get-NetTCPConnection` and host firewall inspection to confirm actual bind addresses. Require disabled helper ports 3033/4416 to remain closed; only the loopback API/router listeners (3010/8086) may be present after the approved opt-in start.
6. Exercise the reviewed core web/API routes through the reproduced same-origin router: initial setup/authentication, a search, video metadata, a short playback/range request, and a persistent library change. Record direct-egress behavior and any network-dependent failure honestly. Verify the unrelated sentinel remains unchanged.
7. Test the native router's static assets, authentication modes, API/media proxying, Host rejection, request/response framing, and connection cleanup independently. Enable each optional helper only after its own artifact and security evidence passes: SABR/BotGuard, bgutil token generation, yt-dlp live streams, FFmpeg offline merge, and whisper live captions (which also require the reviewed yt-dlp path). Caddy is not selected; test it only under a separate reviewed transaction. For each, record startup, function, child permissions, ports, logs, stop/restart, and cleanup. A core pass does not imply optional-feature support.

## D. Stop, restart, update, and rollback

1. Run `plan-stop` with the required roots and no acknowledgement argument, and stop through the identified Starter-owned Job Object, or use Ctrl+C in the narrow foreground runner for helper-runner acceptance. Require the whole managed child tree to exit within the grace period and all owned listeners to close. Restart and check for stale profiles or duplicate processes; do not claim Starter coverage from the helper runner.
2. Test the verified-PID `stop-pid` fallback only with a disposable child whose PID and creation identity the test harness verified. Never use a process name or catalog-supplied PID. Job Object testing remains mandatory.
3. Install a separately reviewed newer package with `install --update`. Require the new receipt/version, successful health, and unchanged data/unrelated sentinels.
4. Disconnect the test VM network and attempt another update. Require an actionable download error, the old receipt/program/configuration to remain intact, and successful health after reconnecting.
5. In a disposable copy of the repository, alter one expected artifact SHA-256 nibble without changing the payload and attempt an update. Require `CHECKSUM_MISMATCH` before swap and verify the old installation and sentinels again. Do not commit this intentionally corrupt copy.
6. Simulate an adaptation before-hash mismatch with a disposable newer upstream file. Require `ADAPTATION_TARGET_MISMATCH` and no partial program change.

## E. Uninstall and explicit data deletion

1. Run ordinary `uninstall`. Require program removal and preservation of data/cache/logs, including the data sentinel and generated configuration. Remove the receipt and verify a second uninstall refuses deletion with `RECEIPT_REQUIRED`.
2. Reinstall the exact reviewed package for the deletion test. On the disposable VM only, request data deletion, first with a wrong/missing phrase and then with the exact phrase read from the reviewed manifest. Require no changes on wrong confirmation; after exact confirmation, require only declared persistent roots to be removed and the unrelated outside sentinel to remain.
3. Inspect logs/receipts for secrets and private data. Redact before attaching evidence. Record any backup-cleanup warning separately from install success.

## F. Result recording

Create an evidence JSON containing at least:

```json
{
  "extensionId": "tubehaus",
  "platform": "windows-x64",
  "windowsVersions": ["10 or 11 — exact build recorded separately"],
  "status": "not-run",
  "passed": false,
  "cleanMachine": false,
  "startedAt": null,
  "completedAt": null,
  "tester": null,
  "evidence": [],
  "blockers": ["Replace with actual observed blockers"],
  "procedure": "docs/smoke-tests/windows-clean-machine.md"
}
```

Change status/passed/cleanMachine/timestamps only to reflect work actually performed. Link redacted logs and artifact/adaptation outputs. Two genuine reviewers must inspect the final bytes and result before `supported` / `passed` is set. The owner’s explicit no-prompt opt-in is a separate narrow exception and does not waive those review or acceptance gates. The current owner-authorized `installable` opt-in does not satisfy those requirements. If any step was not run, leave the clean-machine result not-run or failed with the specific blocker.
