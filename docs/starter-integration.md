# Future Starter integration contract

## Scope and trust boundary

The Launcher/Starter must explicitly consume this repository's catalog and supervise external processes. It must not expect Atlas Server to load extensions in-process. This repository deliberately contains no Starter UI, Atlas core modifications, or general process-manager implementation.

Treat catalog content as untrusted input until validated and reviewed. Catalog readability never grants installation permission. Use HTTPS for catalog distribution and pin the expected catalog/manifest hashes in the Starter's update metadata; TLS and SHA-256 detect changes but do not replace publisher identity/signing review.

## Starter responsibilities

1. **Fetch and validate:** retrieve `catalog.json`, validate its schema, resolve each safe manifest path, recompute `manifestSha256`, and run all semantic checks. Reject duplicate IDs/keys and stale metadata.
2. **Authorize the exact target:** call `assert_installable(manifest, os, architecture)` or the equivalent CLI install/plan operation. Never bypass blocked/failed status or artifact hashes. When the manifest contains the narrow owner-authorized `unverifiedInstallation` policy, present its warning and enforce `acknowledgementRequired`: require the exact `unverified_confirmation` phrase when true or omitted, and skip only the phrase prompt when the owner explicitly recorded false. Never promote support/review fields.
3. **Provide roots:** create four per-user, ACL-protected, absolute, separate non-nested directories for program/data/cache/logs. Typical roots are under the user's local/application-data directory; never let manifest values choose host roots. Administrator elevation is required only when truthfully declared and separately approved.
4. **Stage and verify:** use the helper's install/update transaction or an equivalent implementation. Verify every selected payload after download and before extraction/swap. Preserve receipts and rollback paths. Do not run arbitrary package-manager or shell commands from catalog strings.
5. **Configure:** read the atomic `starter-environment-json-v1` document, validate its extension ID/version, and inject non-secret values into the child environment. Keep secrets only in memory; never log them or write them into the generated JSON. Optional absent secrets are omitted.
6. **Start:** consume `plan-start` argv arrays with `shell=False`, explicit cwd/env, and no command-string concatenation. On Windows, place the entire child tree in a Starter-owned Job Object configured for child termination on handle close. Track actual process handles/IDs and creation times to reduce PID-reuse risk. The repository's narrow `atlas_ext.runner` foreground runner is available for the explicit opt-in, but using it is not evidence of real Starter integration.
7. **Stop:** use the Job Object and graceful period from `plan-stop`. `stop-pid`/`stop_process_tree` is only a narrow fallback for a PID the Starter has already verified; it must never accept a PID or command from catalog data. Prefer Job Object termination over name-based process discovery.
8. **Health:** call only the declared loopback JSON endpoint with timeout/byte limits and no redirects. Check logs and declared ports on failure. Do not send health credentials in URLs.
9. **Update:** require a matching `atlas-extension-receipt-v1`, stage the new version, preserve data, verify all payloads, and roll back on failure. A non-empty unknown program directory is not overwritten.
10. **Uninstall:** require a matching receipt. Preserve data/cache/logs by default. Ask for separate explicit confirmation and the exact phrase before deleting declared persistent roots. Receipt-bound removal remains available for an older installation even if its newer manifest is blocked.

## Helper API and CLI

Python API modules:

- `atlas_ext.validation`: strict loading, schema/semantic manifest and catalog validation.
- `atlas_ext.actions`: install gate and argv/start/stop plan rendering.
- `atlas_ext.install`: transactional install/update and hash-gated adaptations.
- `atlas_ext.config`: non-secret atomic environment JSON.
- `atlas_ext.artifacts`: verified transport and defensive extraction.
- `atlas_ext.lifecycle`: health, receipt-bound uninstall, verified-PID Windows stop fallback.
- `atlas_ext.runner`: narrow native Windows foreground Job Object supervision for the declared process group.

CLI commands emit machine-readable JSON and return nonzero on failure:

```text
atlas-extension --repo-root . validate
atlas-extension --repo-root . validate-manifest --manifest <manifest>
atlas-extension --repo-root . install --manifest <manifest> --os windows --arch x64 \
  --program <program> --data <data> --cache <cache> --logs <logs> \
  [--accept-unverified <exact-policy-phrase>]
atlas-extension --repo-root . install --update [same arguments]
atlas-extension --repo-root . configure --manifest <manifest> --os windows --arch x64 [same roots/policy arguments]
atlas-extension --repo-root . plan-start --manifest <manifest> --os windows --arch x64 [same roots/policy arguments]
atlas-extension --repo-root . plan-stop --manifest <manifest> --os windows --arch x64 [same roots/policy arguments]
atlas-extension --repo-root . run --manifest <manifest> --os windows --arch x64 [same roots/policy arguments] [--smoke-once]
atlas-extension --repo-root . health --manifest <manifest> --os windows --arch x64 [policy arguments]
atlas-extension --repo-root . uninstall --manifest <manifest> [same roots]
atlas-extension --repo-root . uninstall --manifest <manifest> --delete-data --confirmation <exact-phrase> [same roots]
atlas-extension stop-pid --pid <starter-verified-pid> [--force]
```

`plan-start` requires installed files to exist and emits secret references rather than secret values. Python callers can supply secrets directly in memory. CLI secrets are intentionally not accepted as command-line arguments because process listings and logs can expose them.

**TubeHaus uses explicit owner opt-in without typed acknowledgement.** Its installer has no confirmation prompt or `--accept-unverified` argument, and its receipt records `unverified-owner-opt-in`. Other phrase-required policies still return `UNVERIFIED_INSTALLATION_ACKNOWLEDGEMENT_REQUIRED` for missing/wrong phrases before transport or installation writes. Blocked/failed targets and artifact hash mismatches remain failures in either mode. A successful opt-in does not make the package `supported`; its platform and trust fields remain unverified/proposed.

## Receipts and logs

Receipts contain extension ID/version, target, operation, manifest hash, actual installation mode, platform support/verification, trust-review status, artifact sizes/digests, adaptation hashes, and configuration path—never environment secrets. Protect receipts and logs with per-user ACLs. Logs can contain private library data, setup codes, tokens emitted by upstream software, and local paths; redact them before sharing evidence.

## Limitations the Starter must not hide

- Helper tests and the narrow foreground runner do not implement or certify a future Starter's own Job Object integration.
- Local ACLs and anti-reparse checks reduce accidental/unsafe path use but do not defend against a fully privileged local attacker or every race. Immediate child assignment is not a substitute for reviewing startup/child-process behavior.
- SHA-256 pins provide integrity relative to pinned metadata, not publisher authenticity or code safety.
- Real Windows CI executed the scoped installer/runtime path, same-manifest update/restart, and corrupt-update checksum refusal with prior bytes preserved for historical package `0.2.2` and, separately, for current package `0.3.0` in run `50540591312` at exact candidate commit `e89a8a3fcf44c10d2c524717b8556d4f27233567`; current scope is in `windows-ci-main-41edb3d.json`, and any later HEAD requires separate identified evidence. Separate fault-injection tests cover synthetic swap rollback. Clean Windows 10/11 installation, real search/playback, newer-version migration, SSL validation, and independent review remain unverified; see the support matrix and clean-machine procedure.
