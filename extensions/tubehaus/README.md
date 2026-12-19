# TubeHaus extension package

**Status: BLOCKED — not installable.** Target audited: native Windows 10/11 x64, TubeHaus server `v2.10.0` at commit `010a16779ef8a928e3b957e5b1d2cf02e5d258ba`.

This directory contains metadata and small text proposals only; it does not contain the TubeHaus source tree, Atlas core, Android AAR files, runtime binaries, credentials, Docker/WSL2 configuration, or WARP installer.

- `tubehaus.manifest.json` — schema-valid, semantically valid, inert manifest. Every lifecycle action and both proposed processes are disabled.
- `evidence/windows-source-audit.md` — exact-tag findings, proposal disposition, and remaining blockers.
- `evidence/dependency-audit.md` — runtime/transitive dependency findings.
- `evidence/artifact-verification.md` and `artifact-verification-result.json` — payload-derived versus publisher-reported hashes and defensive extraction results.
- `evidence/test-results.md` — current Atlas checks, adapted/router results, and favorable and unfavorable upstream-suite outcomes.
- `evidence/windows-smoke-not-run.json` — explicit **NOT RUN** clean Windows result.
- `patches/` — AGPL license/notices, a 14-target/52-replacement hash-gated source proposal, and an original loopback router proposal.
- `evidence/adaptation-static-verification.json` — exact static application/compilation result for all 14 targets.
- `evidence/adaptation-runtime-verification.json` — 14 reduced-core tests, 16 router tests, and seven loopback checks, with explicit not-run boundaries.

The reduced-core transaction selects only TubeHaus source, the unverified CPython candidate, the license, adaptation, and router. WARP, Deno/SABR, yt-dlp, FFmpeg, bgutil, Caddy, and whisper helpers are not selected; proposed configuration disables them. Linux loopback tests are not real search/playback or native Windows evidence.

Do not enable actions, substitute Docker/WSL2/WARP, or treat catalog readability as installation approval. Next steps are independent source/router/artifact review, CPython payload verification, and the complete clean Windows 10 and 11 procedure in `docs/smoke-tests/windows-clean-machine.md`.
