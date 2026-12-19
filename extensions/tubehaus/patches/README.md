# Proposed TubeHaus adaptations

`native-windows-runtime.v2.10.0.proposed.json` is an **isolated, proposed derivative** of TubeHaus v2.10.0 at commit `010a16779ef8a928e3b957e5b1d2cf02e5d258ba`. It is not applied to the audit checkout, not reviewed by two people, and not executed on Windows.

The adaptation format is `atlas-source-adaptation-v1`. It permits only exact UTF-8 string replacements against pinned before/after SHA-256 hashes; it is not a general patch, script, or shell interpreter. Target paths are relative to the staged program root and begin with `tubehaus/`; `upstreamPath` records the corresponding upstream path.

Changes proposed:

1. Replace offline-save exception cleanup's `rm -rf` with `shutil.rmtree`.
2. Move live-caption temporary files from `/var/tmp` to `HT_STATE/live-captions`.
3. Replace `nice` with Windows `CREATE_BELOW_NORMAL_PRIORITY_CLASS` when available, preserving the intended lower priority rather than simply removing it.

These changes do not resolve the second `rm -rf` in `saved.py`, POSIX `PATH` edits, by-name FFmpeg lookup, dependency locking, Deno/SABR/EJS permissions, browser/process cleanup, optional-route disable gates, routing, binary verification, or clean-machine testing. The proposal is incomplete and insufficient to enable installation.

## Static verification performed

On 2026-12-19, `scripts/verify_tubehaus_adaptation.py` applied the JSON to a temporary extraction of the verified source ZIP. Both before/after hash gates matched and both adapted Python files compiled. The temporary adapted sources were removed. See `../evidence/adaptation-static-verification.json`. This was not a behavioral test, not a Windows test, and not installation approval.

## License and source notice

TubeHaus is distributed under GNU AGPL version 3. These proposed modifications are offered under **AGPL-3.0**, not the repository's MIT license. The complete upstream license is preserved in `LICENSE-AGPL-3.0.txt`; upstream copyright and license notices must remain in every copied or adapted source file. No ownership of upstream copyright is claimed.

Upstream source and the exact corresponding source offer:

- https://github.com/biolend83/tubehaus/tree/010a16779ef8a928e3b957e5b1d2cf02e5d258ba
- https://github.com/biolend83/tubehaus/archive/refs/tags/v2.10.0.zip

The exact original files are identified by SHA-256 in the JSON. Applying the reviewed JSON to those files produces the corresponding adapted files identified by the after-hashes. Do not remove this notice or the upstream AGPL license when distributing adapted source.

## Upstream-update strategy

1. Track `biolend83/tubehaus` commits and submit the cross-platform changes upstream.
2. For every new pinned upstream commit, re-audit and manually rebase the adaptation. Never copy old expected/after hashes to a new version.
3. The installer refuses a missing target, a before-hash mismatch, a replacement that does not match exactly once, or an after-hash mismatch.
4. Retire the local adaptation as soon as the pinned upstream release contains a reviewed equivalent; record that upstream commit in the manifest and evidence.
5. Any new adaptation requires a new package-file hash, security review, and exact-target clean Windows smoke evidence before actions can be enabled.
