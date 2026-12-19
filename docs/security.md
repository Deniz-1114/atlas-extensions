# Security and installation trust model

## Trust decisions

A manifest is untrusted declarative input. Schema validation establishes structure, not safety. Installation requires exact-target evidence, payload-derived hashes, reviewed package files/adaptations, truthful compatibility, and at least two identifiable trust reviewers. The Starter must preserve this fail-closed boundary in its UI and automation; no “run anyway” bypass is part of the contract.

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

Administrator requirements must be explicit and minimized. Per-user installation is the goal for TubeHaus, but no TubeHaus Windows install has run (the Windows helper CI job is not a TubeHaus install). Do not request elevation to bypass a blocked package.

Default listeners must be loopback. TubeHaus proposed ports are API 3010, SABR 3033 (disabled), bgutil 4416 (disabled), and future web proxy 8080 (disabled). LAN/public exposure requires a separate review of authentication, TLS, trusted proxies, rate limits, private data, and host firewall rules. Disabling a port in metadata does not replace verifying the actual socket with OS tools.

## TubeHaus-specific unresolved risks

The exact audited tag starts SABR with Deno `--allow-all` and BotGuard children with `run -A`; bgutil has native `canvas`/`@swc/core` install scripts and unverified FFI/token generation. These are trust blockers, not details to hide behind a checksum. WARP is not included and must remain off by default. Direct egress can change privacy and reliability and is untested.

The proposed local adaptation is AGPL-3.0, isolated, notice-preserving, and hash-gated. Static application/compilation passed, but behavior and Windows runtime did not run. It is incomplete: `saved.py` cleanup, POSIX `PATH` edits, by-name FFmpeg lookup, EJS permissions, optional-route gates, broad Deno permissions, SABR browser/process cleanup, routing, and the complete dependency lock remain unresolved.

## Reporting and updates

Do not open a public issue containing credentials, private user data, or exploit details that would endanger users. Use GitHub's private vulnerability-reporting facility if the repository owner has enabled it; otherwise contact the maintainer through the contact channel listed on the GitHub profile. Include exact commit/schema versions, reproduction steps, and redacted logs.

For updates, re-audit changed source and dependencies, recompute every payload hash, rebase adaptations manually, and rerun clean-target tests. Never carry forward old evidence or adaptation hashes automatically. CI action pins and Python requirements are versioned; review CI changes with the same supply-chain care.
