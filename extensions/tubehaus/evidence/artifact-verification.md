# Artifact verification ledger

Audit date: 2026-12-19. Downloaded payloads were kept outside the repository; no large binary is committed.

> **Historical ledger plus current source addendum:** the v2.10.0 source row and real Windows CI statements below describe package `0.2.2`, not current package `0.3.0`. The current source artifact is unreleased main commit `41edb3dcc8723c8ebaa6ec9a082024735a9e9be3` (upstream VERSION `2.10.0`, package version `2.10.0+main.41edb3d`), 13,575,992 bytes, SHA-256 `8251b2ff8b080513de93f9b8f289f4ae6652f6f1b406331f5e495f70d85b0d98`, 365 ZIP entries, 318 files, 26,448,437 uncompressed bytes, CRC passed, and all 318 files byte-match that exact Git commit. See `artifact-verification-main-41edb3d.json`. A subsequent all-verified-artifact attempt stopped on a CPython release-asset TLS/SSL EOF; it is recorded as a failed download, not a new CPython verification or a full-suite pass. Earlier CPython and optional-artifact evidence below remains scoped to its original payload and is not Windows evidence for main `41edb3d`.

**Status meanings:** `verified` means the payload was downloaded, its size and SHA-256 were recomputed, and the stated archive checks passed. `publisher-reported` means only publisher metadata/checksum text was obtained; the payload was not recomputed. `unverified` means the contract lacks an acceptable payload-derived SHA-256. None of these statuses alone establishes safety, Windows compatibility, clean-target acceptance, or support.

## Payload-derived verification completed

| Artifact | Bytes | Recomputed SHA-256 | Additional checks |
|---|---:|---|---|
| TubeHaus `v2.10.0` source ZIP from the exact pinned `codeload.github.com/biolend83/tubehaus/zip/refs/tags/v2.10.0` URL | 13,523,213 | `2fe034b3a683a51f85e547f3fef66810d4524cae5a834105a24381659a39ada4` | 350 ZIP entries; 26,381,458 uncompressed bytes; `testzip()` returned `None`. All 303 archived files byte-match commit `010a16779ef8a928e3b957e5b1d2cf02e5d258ba`; archive root is `tubehaus-2.10.0/`. |
| CPython `3.12.16+20261215` Windows x64 install-only stripped archive, asset `887276100` | 22,404,750 | `51ce1061f62891598a63d3adefd55d4e6381ac82f2d2dbc7fe352511789831da` | Payload size/SHA-256 recomputed and defensive tar extraction passed on Windows CI in run `50482182207`; the pinned embedded `python.exe` later started TubeHaus/router in real Windows CI. SSL certificate validation and clean Windows 10/11 acceptance remain separate unrun gates. |
| bgutil `2.0.2` tag source ZIP | 129,088 | `df68ee6210e4960757bceae298927fb2ebd4d5cd9d390f9ff3a8287b0d2d1054` | 42 ZIP entries; 426,759 uncompressed bytes; CRC passed. All 31 archived files byte-match commit `26475e9d3665b972c4aeb83b4dbaafcf64b88438`. Optional and not selected. |
| bgutil Python wheel `2.0.2` | 12,778 | `4f488008d25a715837df79472aad06ea052d20e14ad3a02609bbb0fbd746b8be` | Exact `files.pythonhosted.org` wheel URL; size/digest match PyPI metadata; six ZIP entries; CRC passed. Optional and not selected. |
| yt-dlp Python wheel `2026.12.12` | 3,201,786 | `76b13e5485f34841bf10807be1103bb9d8e0551c0aef9aedbfd0e8eb69d9d974` | Exact `files.pythonhosted.org` wheel URL; 1,058 ZIP entries; 10,745,693 uncompressed bytes; CRC passed. Transitive dependencies are not thereby verified. Optional and not selected. |

The current manifest therefore marks **five** payloads verified. The earlier four-payload offline JSON result is historical and predates CPython promotion; it is not the current status. Source comparisons used exact-tag clones and `git ls-tree`/`git show`. A locally recomputed hash is not a publisher signature; the pinned URL and digest together detect later byte changes.

An earlier commit-root TubeHaus ZIP (13,547,013 bytes, SHA-256 `0c9620bef9e9f23555a9e31a92e4f011e1ddf88804735aed1db81581dece0e04`) contained the same 303 file payloads but a different archive root and ZIP bytes. It is **not** the artifact pinned to the exact tag URL above; digests must never be transferred between URL forms.

## Publisher-reported only; payload not verified

| Artifact | Metadata bytes | Publisher SHA-256 | Evidence limitation |
|---|---:|---|---|
| Deno `v2.9.9` `deno-x86_64-pc-windows-msvc.zip` | 44,360,302 | `efdeb5d780faba02b4af2dddaaae6b360c188f97f0e43774df56e0240b7aeade` | Publisher `.zip.sha256sum` text was retrieved. The ZIP payload was not recomputed. Optional and not selected. |
| yt-dlp `2026.12.12` `yt-dlp.exe` | 23,676,803 | `4ecf269cf8d492df9a1e5c8b52658a2b531bb18cb7739045229707fa3d8c76b6` | Publisher `SHA2-256SUMS` text was retrieved. The executable payload was not recomputed; plugin compatibility is unverified. Optional and not selected. |
| FFmpeg `n8.1.4-43-gfc652537fd` Win64 LGPL shared ZIP | 81,419,728 | `275ecd881e628915b1f3d523d2bff857139cd63de43ff7c1d97b43ea62732f50` | Publisher `checksums.sha256` text was retrieved. The ZIP payload was not recomputed. Optional and not selected. |

## Unverified or unavailable

- **Caddy `v2.11.9` Windows amd64 ZIP:** publisher checksum text supplies SHA-512 `98753d5d42650383d00619ac70917a217141f9e92314185bf6c1b8b439cfcfdf8393da0ebb4675c8cb3b23d29a19aabe99dc5aca64fa1bfc3a1ba22509b06871`, not the contract's payload-derived SHA-256. Payload size and SHA-256 remain null. Caddy is not selected.
- **whisper.cpp `v1.9.4`:** release query returned zero assets. No verified Windows binary/model artifact is claimed; whisper remains blocked and disabled.
- **bgutil `2.0.2` release ZIP:** metadata size 8,106 bytes. Direct and `gh release download` attempts failed with EOF. It is not used as a manifest artifact; the separately verified tag source ZIP is used instead. bgutil remains optional and disabled.

## Transport record

Initial direct `curl` attempts to `release-assets.githubusercontent.com` failed with `SSL_ERROR_SYSCALL`; initial `urllib` and `gh` attempts failed with TLS/SSL EOF. Those failed local routes were not represented as successful downloads. Subsequent GitHub Actions download/recompute jobs succeeded for the pinned CPython payload and the other verified artifacts; the exact run IDs are recorded in the manifest/evidence. Small checksum texts and release API metadata never substituted for payload verification. Exact PyPI wheel URLs and `codeload.github.com` source ZIP URLs succeeded.

## Enablement rule

Every artifact selected by an enabled install/update transaction must be `verified` with method `recomputed-sha256`, an exact size/digest, and evidence. Publisher-reported values fail the installation gate. The reduced-core transaction selects only the verified TubeHaus source and verified CPython, plus hash-pinned local package files; optional helper artifacts are not selected. The separate owner-authorized unverified opt-in explicitly omits typed acknowledgement at the owner's request because clean Windows 10/11 evidence and independent trust review remain incomplete; this does not promote support. Artifact verification does not grant supported status.
