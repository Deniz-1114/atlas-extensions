# Artifact verification ledger

Audit date: 2026-12-19. Downloaded payloads were kept outside the repository under `/tmp`; no large binary is committed.

**Status meanings:** `verified` means the payload was downloaded, its size and SHA-256 were recomputed locally, and the stated archive checks passed. `publisher-reported` means only publisher metadata/checksum text was obtained; the payload was not recomputed. `unverified` means the repository contract does not have an acceptable payload-derived SHA-256. None of these statuses alone establishes safety, Windows compatibility, or installability.

## Payload-derived verification completed

| Artifact | Bytes | Recomputed SHA-256 | Additional checks |
|---|---:|---|---|
| TubeHaus `v2.10.0` source ZIP from the exact pinned `codeload.github.com/biolend83/tubehaus/zip/refs/tags/v2.10.0` URL | 13,523,213 | `2fe034b3a683a51f85e547f3fef66810d4524cae5a834105a24381659a39ada4` | 350 ZIP entries; 26,381,458 uncompressed bytes; `testzip()` returned `None`. All 303 archived files byte-match the 303 files in commit `010a16779ef8a928e3b957e5b1d2cf02e5d258ba`; none missing or different. Archive root is `tubehaus-2.10.0/`. |
| bgutil `2.0.2` tag source ZIP | 129,088 | `df68ee6210e4960757bceae298927fb2ebd4d5cd9d390f9ff3a8287b0d2d1054` | 42 ZIP entries; 426,759 uncompressed bytes; CRC passed. All 31 archived files byte-match commit `26475e9d3665b972c4aeb83b4dbaafcf64b88438`; none missing or different. |
| bgutil Python wheel `2.0.2` | 12,778 | `4f488008d25a715837df79472aad06ea052d20e14ad3a02609bbb0fbd746b8be` | Downloaded from the exact `files.pythonhosted.org` wheel URL; size/digest match PyPI metadata; six ZIP entries; CRC passed. Wheel metadata says Python >=3.8. |
| yt-dlp Python wheel `2026.12.12` | 3,201,786 | `76b13e5485f34841bf10807be1103bb9d8e0551c0aef9aedbfd0e8eb69d9d974` | Downloaded from the exact `files.pythonhosted.org` wheel URL; size/digest match PyPI metadata; 1,058 ZIP entries; 10,745,693 uncompressed bytes; CRC passed. Wheel metadata says Python >=3.11. Transitive dependencies are not thereby verified. |

The repository helper also defensively extracted the four verified payloads: TubeHaus 303 files, yt-dlp wheel 1,058 files, bgutil wheel 6 files, and bgutil source 31 files. Machine-readable results are in `artifact-verification-result.json`.

The source comparisons used `git ls-tree` and `git show <commit>:<path>` against separate exact-tag clones. A locally recomputed hash is not a publisher signature; the pinned digest is what detects later byte changes.

An earlier commit-root TubeHaus ZIP (13,547,013 bytes, SHA-256 `0c9620bef9e9f23555a9e31a92e4f011e1ddf88804735aed1db81581dece0e04`) contained the same 303 file payloads but a different archive root and ZIP bytes. It is **not** the artifact pinned to the exact tag URL above; this demonstrates why the URL and digest must be recorded together.

## Publisher-reported only; payload not verified

| Artifact | Metadata bytes | Publisher SHA-256 | Evidence limitation |
|---|---:|---|---|
| Deno `v2.9.9` `deno-x86_64-pc-windows-msvc.zip` | 44,360,302 | `efdeb5d780faba02b4af2dddaaae6b360c188f97f0e43774df56e0240b7aeade` | Publisher `.zip.sha256sum` text was retrieved. The ZIP payload download failed; no local digest was computed. |
| yt-dlp `2026.12.12` `yt-dlp.exe` | 23,676,803 | `4ecf269cf8d492df9a1e5c8b52658a2b531bb18cb7739045229707fa3d8c76b6` | Publisher `SHA2-256SUMS` text was retrieved. The executable payload download failed; plugin compatibility is also unverified. |
| FFmpeg `n8.1.4-43-gfc652537fd` Win64 LGPL shared ZIP | 81,419,728 | `275ecd881e628915b1f3d523d2bff857139cd63de43ff7c1d97b43ea62732f50` | Publisher `checksums.sha256` text was retrieved for asset `ffmpeg-n8.1.4-43-gfc652537fd-win64-lgpl-shared-8.1.zip`. The ZIP payload was not downloaded or recomputed. |

## Unverified or unavailable

- **CPython `3.12.16+20261215` Windows x64 install-only stripped archive:** metadata size 22,404,750 bytes; exact asset name `cpython-3.12.16+20261215-x86_64-pc-windows-msvc-install_only_stripped.tar.gz`, asset ID `887276100`. Payload retrieval failed. The publisher release API reports `sha256:51ce1061f62891598a63d3adefd55d4e6381ac82f2d2dbc7fe352511789831da`; this is audit metadata only, not a locally recomputed digest, and it has not been promoted to the manifest pin. Archive layout, pip, certificates, and native startup remain unverified.
- **Caddy `v2.11.9` Windows amd64 ZIP:** publisher checksum text supplies SHA-512 `98753d5d42650383d00619ac70917a217141f9e92314185bf6c1b8b439cfcfdf8393da0ebb4675c8cb3b23d29a19aabe99dc5aca64fa1bfc3a1ba22509b06871`, not the contract's payload-derived SHA-256. Payload size and SHA-256 remain null.
- **whisper.cpp `v1.9.4`:** release query returned zero assets. Upstream Dockerfile builds from source and downloads a model; no verified Windows binary/model artifact is claimed.
- **bgutil `2.0.2` release ZIP:** metadata size 8,106 bytes. Direct and `gh release download` attempts failed with EOF. It is not used as a manifest artifact; the verified tag source ZIP is used instead.

## Transport record

Direct `curl` attempts to `release-assets.githubusercontent.com` failed with `SSL_ERROR_SYSCALL`; `urllib` and `gh` attempts failed with TLS/SSL EOF. Small checksum texts and release API metadata succeeded through page/API retrieval, but neither verifies payload bytes. Exact PyPI wheel URLs and `codeload.github.com` source ZIP URLs succeeded. Failed routes were not represented as successful downloads.

## Enablement rule

Every artifact selected by an enabled install/update transaction must be `verified` with method `recomputed-sha256`, an exact size/digest, and evidence. Publisher-reported values are useful for audit comparison but fail the installation gate. The current reduced-core transaction selects only the verified TubeHaus source and the unverified CPython candidate, plus local package files; optional helper artifacts are not selected. CPython therefore remains a hard blocker even before the separately disabled lifecycle actions and missing Windows evidence are considered.
