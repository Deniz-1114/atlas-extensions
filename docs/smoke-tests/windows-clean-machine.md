# Clean Windows 10/11 x64 smoke-test procedure

## Current expected result: NOT RUN / BLOCKED

No step below has been executed on a clean Windows machine for TubeHaus. The current manifest must reject installation with `EXTENSION_NOT_INSTALLABLE`. A successful negative test proves only that the gate fails closed; it is **not** platform support evidence and must not change `windows-smoke-not-run.json` to passed.

The current 14-target/52-replacement source proposal and native router have static and hermetic Linux results only. Fourteen reduced-core tests, 16 router protocol tests, and seven loopback checks pass; real search/playback and every clean-machine step below remain unrun. The selected CPython payload is still unverified and all actions/processes remain disabled.

The full procedure also requires a real future Starter with Job Object supervision. This repository intentionally does not include that process manager. Do not substitute Docker, WSL2, WARP, the TubeHaus desktop app, or an unreviewed manual command sequence.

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
   python scripts/verify_tubehaus_adaptation.py --source "$env:USERPROFILE\AtlasArtifactCache\tubehaus-source-v2-10-0.zip" --runtime-tests
   ```

   Save the JSON output. For the current manifest, four artifacts should verify and five should be explicitly skipped. Any skipped artifact selected by a future enabled transaction blocks the test.

## B. Current negative gate test (safe to run now)

Use new, separate roots under `$env:LOCALAPPDATA\AtlasSmoke` and run the install command with `--os windows --arch x64`. Capture stderr and `$LASTEXITCODE`.

Expected: nonzero exit, JSON error code `EXTENSION_NOT_INSTALLABLE`, no download transport, and no program installation. Also run `health` with the same target and expect the same gate error before any network request. Record this as a **negative helper test only**. Stop here for the current TubeHaus package; do not proceed by editing status or enabling actions.

## C. Full install/configure/start/health procedure (only after blockers are resolved)

1. Create the four separate per-user roots. Place a sentinel file such as `user-sentinel.txt` in the data root and an unrelated sentinel outside all four roots. Record their hashes.
2. Run `install` with the exact reviewed manifest and explicit Windows x64 target. Require a matching `atlas-extension-receipt-v1`; verify artifact/adaptation hashes and that program files are outside data/cache/logs.
3. Run `configure`. Parse the generated `starter-environment-json-v1` JSON. Confirm extension ID/version, `HT_BIND=127.0.0.1`, direct egress (`HT_YT_PROXY=''`), and WARP/rotation/SABR/yt-dlp/EJS/FFmpeg/offline-save/autosave/live-caption helpers off for the reduced core. Confirm router and server environment declarations match and no secret values are written. Inject any optional secrets through the Starter in memory, never through CLI arguments or files.
4. Run `plan-start`; inspect every argv value, cwd, and environment entry. Require `shell: false` and `windowsJobObjectRequired: true`. Start through the real Starter's Job Object, recording process handles/IDs and creation times. Do not start with an unreviewed shell command.
5. Run `health` through the reviewed router and require the expected JSON field/value. Additionally verify TubeHaus reports `warp_proxy: false`, `warp_rotate: false`, and every reduced-core `features` value false. Use `Get-NetTCPConnection` and host firewall inspection to confirm actual bind addresses. Require disabled helper ports 3033/4416 to remain closed; only the reviewed loopback API/router listeners (3010/8080) may be present after an approved start.
6. Exercise the reviewed core web/API routes through the reproduced same-origin router: initial setup/authentication, a search, video metadata, a short playback/range request, and a persistent library change. Record direct-egress behavior and any network-dependent failure honestly. Verify the unrelated sentinel remains unchanged.
7. Test the native router's static assets, authentication modes, API/media proxying, Host rejection, request/response framing, and connection cleanup independently. Enable each optional helper only after its own artifact and security evidence passes: SABR/BotGuard, bgutil token generation, yt-dlp live streams, FFmpeg offline merge, and whisper live captions (which also require the reviewed yt-dlp path). Caddy is not selected; test it only under a separate reviewed transaction. For each, record startup, function, child permissions, ports, logs, stop/restart, and cleanup. A core pass does not imply optional-feature support.

## D. Stop, restart, update, and rollback

1. Run `plan-stop` and stop through the Starter-owned Job Object. Require the whole child tree to exit within the grace period and all owned listeners to close. Restart and check for stale Chrome/SABR profiles or duplicate processes.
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

Change status/passed/cleanMachine/timestamps only to reflect work actually performed. Link redacted logs and artifact/adaptation outputs. Two reviewers must inspect the result before `supported` / `passed` and `installable` are set. If any step was not run, leave the result not-run or failed with the specific blocker.
