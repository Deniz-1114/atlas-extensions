# Security and installation trust model

## Trust decisions

A manifest is untrusted declarative input. Schema validation establishes structure, not safety. The normal reviewed installation path requires exact-target evidence, payload-derived hashes, reviewed package files/adaptations, truthful compatibility, and at least two identifiable trust reviewers. The Starter must preserve this fail-closed boundary in its UI and automation.

Manifest contract `1.2.0` also defines `unverifiedInstallation` as a narrow **owner-authorized exception**, not a self-service “run anyway” flag. It requires an exact phrase by default; `acknowledgementRequired: false` is an explicit owner-recorded alternative that must omit the phrase. The repository owner authorized the TubeHaus reduced-core per-user Windows opt-in on 2026-12-19 and separately requested removal of its typed prompt. Blocked/failed targets still fail, every selected artifact still requires recomputed SHA-256, transactions/rollback and data preservation remain mandatory, and support/review fields are not promoted. Other extensions and optional helpers receive no authorization from the TubeHaus exception.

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

Administrator requirements must be explicit and minimized. TubeHaus uses a per-user install and does not request elevation. Real `windows-latest` CI has now executed the per-user PowerShell installer and native Job Object smoke path; the exact scoped result is `extensions/tubehaus/evidence/windows-ci-install-run.json`. This is not clean Windows 10/11 acceptance or independent review. Never request elevation to bypass a blocked/failed package or an artifact mismatch.

Default listeners must be loopback. TubeHaus reduced-core ports are API 3010 and web router 8086, both enabled only for the acknowledged opt-in; SABR 3033 and bgutil 4416 remain disabled. Real Windows CI checked the declared health endpoint, but clean-machine socket/firewall inspection remains required. LAN/public exposure requires a separate review of authentication, TLS, trusted proxies, rate limits, private data, and host firewall rules. Metadata does not replace verifying actual sockets with OS tools.

## TubeHaus-specific unresolved risks

The exact audited tag starts SABR with Deno `--allow-all` and BotGuard children with `run -A`; bgutil has native `canvas`/`@swc/core` install scripts and unverified FFI/token generation. These are trust blockers, not details to hide behind a checksum. WARP is not included and must remain off by default. Direct egress can change privacy and reliability and is untested.

The local adaptation is AGPL-3.0, isolated, notice-preserving, and hash-gated. Static application/compilation, hermetic reduced-core/router tests, and scoped real Windows server/router/installer smoke have passed as separately identified in the evidence. Scoped CI also passed a same-manifest update/restart and corrupt-update checksum refusal with prior bytes preserved; separate fault-injection tests cover program/configuration swap rollback. Independent review, real search/playback, newer-version migration, SSL certificate validation, and clean Windows 10/11 behavior remain unverified. Optional-helper risks are not resolved by the core smoke: `saved.py` cleanup behavior, POSIX `PATH` edits, by-name FFmpeg lookup, EJS permissions, optional-route gates, broad Deno permissions, SABR browser/process cleanup, and the complete optional dependency lock remain excluded or unresolved.

## Reporting and updates

Do not open a public issue containing credentials, private user data, or exploit details that would endanger users. Use GitHub's private vulnerability-reporting facility if the repository owner has enabled it; otherwise contact the maintainer through the contact channel listed on the GitHub profile. Include exact commit/schema versions, reproduction steps, and redacted logs.

For updates, re-audit changed source and dependencies, recompute every payload hash, rebase adaptations manually, and rerun clean-target tests. Never carry forward old evidence or adaptation hashes automatically. CI action pins and Python requirements are versioned; review CI changes with the same supply-chain care.
