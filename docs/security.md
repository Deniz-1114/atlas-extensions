# Security and installation trust model

## Trust decisions

A manifest is untrusted declarative input. Schema validation establishes structure, not safety. The normal reviewed installation path requires exact-target evidence, payload-derived hashes, reviewed package files/adaptations, truthful compatibility, and at least two identifiable trust reviewers. The Starter must preserve this fail-closed boundary in its UI and automation.

Manifest contract `1.2.0` also defines `unverifiedInstallation` as a narrow **owner-authorized exception**, not a self-service “run anyway” flag. It requires an exact phrase by default; `acknowledgementRequired: false` is an explicit owner-recorded alternative that must omit the phrase. The repository owner authorized the TubeHaus reduced-core per-user Windows opt-in on 2026-12-19 and freshly retained its no-typed-prompt exception for package `0.3.0` / unreleased server main `41edb3dcc8723c8ebaa6ec9a082024735a9e9be3` (upstream VERSION `2.10.0`). This is not the separate `app-v3.0.0` desktop release. Blocked/failed targets still fail, every selected artifact still requires recomputed SHA-256, transactions/rollback and data preservation remain mandatory, and support/review fields are not promoted. Other extensions and optional helpers receive no authorization from the TubeHaus exception.

Review source and runtime behavior, transitive dependencies, lifecycle/install scripts, native FFI, child privileges, network exposure, license notices, update provenance, and data deletion. A checksum proves byte identity relative to reviewed metadata, not that bytes are safe or authentically published. Publisher-reported hashes alone are insufficient for enabled transactions.

## Download and extraction defenses

- HTTPS only, explicit per-artifact host allowlists, and validation on every redirect hop.
- No URL credentials, fragments, backslashes, or control characters.
- Exact byte limits, pinned sizes where available, truncated-download detection, and cleanup of newly created partial files without deleting pre-existing files.
- Independent size/SHA-256 verification after transport and before extraction.
- Manual ZIP/tar copying rather than `extractall`; rejection of traversal, absolute paths, links/reparse points, special files, encrypted entries, duplicate/case-colliding outputs, and extraction bombs.
- Per-artifact and cumulative extraction budgets. Extraction happens in a fresh staging directory.

## Path and command defenses

Only four Starter-supplied root templates are accepted. Relative paths reject parent traversal, drive/absolute forms, backslashes, Windows device names, trailing dots/spaces, and alternate data streams. Existing symlink roots and manifest-controlled symlink/reparse components are rejected. Program/data/cache/log roots must be separate and non-nested.

Process plans are argv arrays with `shell=False`; shell metacharacters remain literal argument content. The catalog cannot define arbitrary shell commands, choose arbitrary PIDs, or escape approved roots. `taskkill` is fixed-argument fallback code for a Starter-verified Windows PID only; Job Object supervision is preferred.

These checks do not eliminate every time-of-check/time-of-use race or a malicious administrator/local process with equivalent privileges. The Starter must use per-user ACLs, handle-based process identity, and safe directory handling appropriate to Windows.

## Transaction and data safety

Downloads and adaptations occur in staging. Existing program/configuration paths move to rollback backups only after all artifacts verify. Failures restore the old installation where possible and return actionable errors; rollback-cleanup failures preserve backup paths for support. Updates require a matching receipt, and unknown non-empty program directories are not overwritten.

Program and persistent data are separate. Uninstall requires a receipt and preserves data/cache/logs by default. Explicit data deletion requires the exact phrase and removes only declared persistent roots. Backups or cleanup warnings must not be represented as a failed installation after a successful swap.

## Secrets, logs, admin, and network

Secrets are null in manifests and injected in memory. They are forbidden in generated environment JSON, receipts, command-line arguments, and evidence. Optional secrets are omitted when absent. Protect configuration, receipts, and logs with user-only ACLs; upstream logs may contain setup codes or private data even when the helper did not log a secret.

Administrator requirements must be explicit and minimized. TubeHaus uses a per-user install and does not request elevation. Real `windows-latest` CI executed the per-user PowerShell installer and native Job Object smoke path for historical package `0.2.2` and, separately, for current package `0.3.0` in run `50540591312` at exact candidate commit `e89a8a3fcf44c10d2c524717b8556d4f27233567`. The historical result is `extensions/tubehaus/evidence/windows-ci-install-run.json`, with `appliesToCurrentPackage: false`; the current result is `windows-ci-main-41edb3d.json`. Any later HEAD requires separate identified evidence. Neither record is clean Windows 10/11 acceptance or independent review. Never request elevation to bypass a blocked/failed package or an artifact mismatch.

Default listeners must be loopback. TubeHaus reduced-core ports are API 3010 and web router 8086, both enabled only for the owner-authorized no-prompt opt-in; SABR 3033 and bgutil 4416 remain disabled. Historical package `0.2.2` Windows CI checked the declared health endpoint; current-payload scoped CI is separate, and clean-machine socket/firewall inspection remains required in either case. LAN/public exposure requires a separate review of authentication, TLS, trusted proxies, rate limits, private data, and host firewall rules. Metadata does not replace verifying actual sockets with OS tools.

Upstream `STATE/config.json` can supply public/account/guest/invite/OIDC settings when corresponding environment values are absent, so a preserved configuration must not be assumed to equal a clean state. Focused Linux tests and one non-secret process fixture characterize selected fallback/lockout behavior only; they are not persisted-settings migration, authentication, public-mode, OIDC, or admin-token acceptance. Loopback bind/Host restrictions and upstream personal-route checks are separate controls and do not close those acceptance gates.

## TubeHaus-specific unresolved risks

The exact audited v2.10.0 tag and selected main-snapshot delta require separate review; the historical tag starts SABR with Deno `--allow-all` and BotGuard children with `run -A`; bgutil has native `canvas`/`@swc/core` install scripts and unverified FFI/token generation. These are trust blockers, not details to hide behind a checksum. WARP is not included and must remain off by default. Direct egress can change privacy and reliability and is untested.

The local adaptation is AGPL-3.0, isolated, notice-preserving, and hash-gated. For current main `41edb3d`, static application/compilation, 21 Linux/hermetic reduced-core tests, 16 router tests, 7 loopback checks, and 10 local real-process checks passed. Scoped real Windows server/router/installer smoke passed for historical package `0.2.2` and, separately, for current package `0.3.0` in run `50540591312` at exact candidate commit `e89a8a3fcf44c10d2c524717b8556d4f27233567`; historical results are not transferred, the current scope is in `windows-ci-main-41edb3d.json`, and any later HEAD requires separate identified evidence. The current adaptation has 15 targets/53 replacements and rejects nonzero `HT_READAHEAD`. The identified current run also passed a same-manifest update/restart and corrupt-update checksum refusal with prior bytes preserved; separate fault-injection tests cover synthetic program/configuration swap rollback. Independent review, real search/playback, newer-version migration, SSL certificate validation, and clean Windows 10/11 behavior remain unverified/not-run. Optional-helper risks are not resolved by the core smoke: `saved.py` cleanup behavior, POSIX `PATH` edits, by-name FFmpeg lookup, EJS permissions, optional-route gates, broad Deno permissions, SABR browser/process cleanup, and the complete optional dependency lock remain excluded or unresolved. Enabling SABR and supplying Deno is outside owner approval; the flag alone cannot launch an unconfigured Deno, but the upstream `--allow-all` path remains unapproved and untested.

## Reporting and updates

Do not open a public issue containing credentials, private user data, or exploit details that would endanger users. Use GitHub's private vulnerability-reporting facility if the repository owner has enabled it; otherwise contact the maintainer through the contact channel listed on the GitHub profile. Include exact commit/schema versions, reproduction steps, and redacted logs.

For updates, re-audit changed source and dependencies, recompute every payload hash, rebase adaptations manually, and rerun clean-target tests. Never carry forward old evidence or adaptation hashes automatically. CI action pins and Python requirements are versioned; review CI changes with the same supply-chain care.
