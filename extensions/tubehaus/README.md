# TubeHaus extension package

**Status: BLOCKED — not installable.** Target audited: native Windows 10/11 x64, TubeHaus server `v2.10.0` at commit `010a16779ef8a928e3b957e5b1d2cf02e5d258ba`.

This directory contains metadata and small text adaptations only; it does not contain the TubeHaus source tree, Atlas core, Android AAR files, runtime binaries, credentials, Docker/WSL2 configuration, or WARP installer.

- `tubehaus.manifest.json` — schema-valid, semantically valid, inert manifest. Every lifecycle action and process is disabled.
- `evidence/windows-source-audit.md` — exact-tag blockers and the separate unverified core-only question.
- `evidence/dependency-audit.md` — runtime/transitive dependency findings.
- `evidence/artifact-verification.md` and `artifact-verification-result.json` — payload-derived versus publisher-reported hashes and defensive extraction results.
- `evidence/test-results.md` — exact-tag Linux tests, including the earlier network-affected failure; no Windows result.
- `evidence/windows-smoke-not-run.json` — explicit **NOT RUN** clean Windows result.
- `patches/` — AGPL license/notices and an isolated, hash-gated proposed adaptation.
- `evidence/adaptation-static-verification.json` — static application/compilation only; runtime and Windows remain untested.

The proposed configuration turns WARP, rotation, SABR, and live captions off and selects direct egress. It is not evidence that direct egress or a reduced core works. Do not enable actions, substitute Docker/WSL2/WARP, or treat catalog readability as installation approval.

Next step: upstream/reviews must resolve the documented source and privilege blockers, produce a fully pinned and payload-verified dependency set, and pass `docs/smoke-tests/windows-clean-machine.md` on clean Windows 10 and 11 x64 machines.
