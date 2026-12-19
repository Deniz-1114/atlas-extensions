# Extension author guide

Use this process for a new external extension. The fictional `docs/examples/minimal.manifest.json` shows structure only; its `example.test` values are not evidence.

## 1. Define the external contract

Identify the upstream project, exact commit/tag, license, executable entry points, child processes, ports, URLs, environment, persistent files, optional integrations, and uninstall behavior. Atlas Server does not provide a general extension-loading API. Design for a future Starter to supervise external processes; do not add Atlas core source or assume an in-process plugin API.

The initial target is Windows 10/11 x64. Do not claim Linux, macOS, ARM, Atlas, or Starter compatibility without exact-target evidence. Atlas Android `.aar` files remain Atlas-only and must not be repackaged here.

## 2. Audit source and runtime dependencies

Read source, packaging, lockfiles, entry points, and runtime calls—not just the README. Record exact file/line evidence for blockers. Distinguish:

- a defect on one optional feature path from failure of every core route;
- a configuration-fixable default from an unavoidable source adaptation;
- publisher claims from tests you actually ran;
- Linux/upstream tests from native Windows evidence.

Inspect transitive dependencies and install scripts. A wheel or source ZIP hash does not verify its transitive dependency set. Do not silently substitute Docker, WSL2, or WARP. The initial TubeHaus default must not install or require them.

## 3. Start blocked and inert

Copy the example to `extensions/<id>/<id>.manifest.json`. Set real identity/upstream/license fields, `status: "blocked"` or `"unverified"`, truthful platform status, and `enabled: false` for every action/process. Set Atlas/Starter compatibility to `null` until tested.

Add evidence files under the extension's `evidence/` directory. Evidence paths cannot traverse outside the package. Record clean-machine results explicitly as `not-run` until they happen.

Do **not** add `unverifiedInstallation` to bypass this process. That field is reserved for a narrow, explicit repository-owner authorization; it is not self-service approval. Acknowledgement is required by default. Only an explicit owner-recorded `acknowledgementRequired: false` omits the phrase, as separately requested for TubeHaus. The TubeHaus-only exception does not authorize other extensions, optional helpers, blocked/failed targets, or artifact-hash bypasses.

## 4. Pin and verify every artifact

Choose exact versions and exact URLs. Download payloads to an external cache, not Git. Recompute size and SHA-256 independently, test archive CRCs where applicable, and inspect extraction with the defensive helper. Only then set:

```json
"verification": {
  "status": "verified",
  "method": "recomputed-sha256",
  "checkedAt": "YYYY-MM-DD",
  "evidence": ["evidence/artifact-verification.md"]
}
```

Use `publisher-reported` when only publisher metadata/text was obtained and `unverified` when the contract lacks an acceptable payload-derived SHA-256. Both fail enabled install/update transactions. Record failed downloads and do not fill gaps with guesses.

Run:

```sh
python scripts/verify_verified_artifacts.py --manifest extensions/<id>/<id>.manifest.json --cache /external/cache
```

The script recomputes only entries marked `verified` and clearly lists skipped candidates. Review the output; it is not an install gate by itself.

## 5. Add small package files and adaptations only when necessary

Package files need a local SHA-256, license, destination, and review status. Keep large binaries, full upstream source trees, credentials, and private configuration out of Git.

If an unavoidable adaptation is needed:

1. Isolate it under `extensions/<id>/patches/`.
2. Preserve upstream copyright/license notices and include the applicable license and corresponding-source offer.
3. Use exact UTF-8 replacements with expected and adapted SHA-256 hashes; never embed a shell script.
4. Document why configuration cannot solve the problem and what behavior remains untested.
5. Track upstream commits, manually rebase/recompute hashes, submit changes upstream, and retire the adaptation when possible.
6. Require independent review and exact-target runtime tests before enabling the normal reviewed path. Any separate unverified opt-in needs explicit owner authorization and remains proposed/unverified.

`apply_source_adaptation()` refuses unknown source hashes, missing targets, replacements not matching exactly once, and result-hash mismatches. Installation applies adaptations only in staging.

## 6. Declare lifecycle, data, and exposure

Declare install/configure/start/stop/health/update/uninstall actions, but keep them disabled until every normal gate is satisfied or a separate explicit owner-authorized unverified opt-in applies. Use literal argv arrays, not command strings. Name a process group for the Starter's Job Object. Declare all ports and loopback/LAN/public exposure, firewall/auth needs, admin requirements, environment variables, optional secrets, and persistent roots.

Program and user data must be separate. Uninstall preserves data/cache/logs by default. Data deletion requires the exact phrase in the manifest and is appropriate only after explicit user confirmation.

Never put passwords, tokens, private keys, OIDC secrets, password hashes, or private URLs in the manifest. Secrets have `value: null` and are injected by the Starter in memory. Optional secrets are omitted if not supplied.

## 7. Validate, review, and test

Run:

```sh
python scripts/validate_repository.py
python scripts/sync_catalog.py       # after intentional manifest changes
python scripts/sync_catalog.py --check
python -m unittest discover -s tests -v
```

Obtain at least two identifiable trust reviews covering source, dependency scripts, artifacts, adaptations, ports, data deletion, and lifecycle behavior. Attach the actual review evidence; adding two names is not a review.

Follow `smoke-tests/windows-clean-machine.md` on clean Windows 10 and 11 x64 systems. Test install, configure, start, health, stop, successful update, failed-update rollback, and uninstall/data preservation. Only then change the exact target to `supported` / `passed` and remove any unverified warning/acknowledgement requirement through the normal reviewed path; regenerate the catalog and repeat all validation. An owner-authorized opt-in may enable actions earlier, but it does not satisfy these support requirements.

A catalog entry is an index, not a security boundary or support guarantee.
