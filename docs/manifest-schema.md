# Manifest and catalog schema reference

Current manifest contract version: **`1.2.0`**; separate catalog contract version: **`1.0.0`**. Files:

- `schema/extension-manifest.v1.schema.json`
- `schema/catalog.v1.schema.json`

Both use JSON Schema 2020-12 and disallow unknown properties. `tools/atlas_ext/validation.py` adds semantic checks that JSON Schema alone cannot express. Validation uses pinned `fastjsonschema==2.22.3`; strict JSON loading also rejects duplicate keys, non-UTF-8 input, oversized documents, and non-finite numbers.

## Versioning policy

- Patch (`1.0.x`): documentation or validation clarifications that do not change accepted meaning.
- Minor (`1.x.0`): backward-compatible additive contract changes; update `schemaVersion`, documentation, validators, and tests together.
- Major (`2.0.0`): breaking field or lifecycle semantics; add a new versioned schema file and an explicit Starter migration path.
- Catalog entries carry the manifest's exact bytes in `manifestSha256`. `scripts/sync_catalog.py` generates metadata from manifests; `--check` fails on drift.
- Evidence and artifact verification dates use `YYYY-MM-DD`; catalog `updatedAt` is a real UTC timestamp ending in `Z`.

## Identity, upstream, license, and compatibility

`id` is a stable lowercase DNS-like identifier; `version` is the extension package's semantic version, independent of `upstream.version`. `upstream.commit` is the exact audited 40-character commit. `license` identifies the extension/upstream license; third-party artifacts retain their own licenses and notices.

`compatibility.atlas` and `compatibility.starter` must be exact tested versions or `null`. A non-null claim requires evidence. Do not infer compatibility from a shared API shape or latest-release metadata. Atlas core has no general extension-loading API in the audited source; this contract is for an external Starter, not imaginary in-process loading.

## Status and platform evidence

Extension status is one of `installable`, `unverified`, `blocked`, or `deprecated`. Each platform declares OS, architecture, OS versions, `support` (`supported`, `unverified`, `blocked`), `verification` (`not-run`, `passed`, `failed`, `blocked`), evidence, and notes.

A supported/passed target requires an installable extension and evidence. Any non-installable extension must have every action and process disabled. `valid: true` in validator output means readable and consistent; it does **not** mean installable or supported. The CLI reports validity, installability, acknowledgement requirements, and platform state separately.

`unverifiedInstallation` is an additive `1.2.0` exception for a narrow owner-authorized opt-in. It requires `status: installable` and truthful unverified platform/review metadata. `acknowledgementRequired` defaults to `true`, in which case `confirmationPhrase` is mandatory. An explicit `false` records owner opt-in without typed acknowledgement and must omit `confirmationPhrase`. Neither form permits blocked/failed targets, bypasses recomputed artifact hashes or transaction safeguards, authorizes other extensions, or promotes support/review status. TubeHaus is the only current authorized use and explicitly omits the prompt at the owner's request; its clean Windows 10/11 verification remains `not-run` regardless of historical or current-payload scoped `windows-latest` CI, which is recorded in separate receipts.

Evidence may be an HTTPS URL or a portable file inside the extension directory. Parent traversal, absolute paths, backslashes, links escaping the package, and missing local files are rejected.

## Dependencies and artifacts

Every dependency has an exact numeric/PEP-440-like `version`, required/optional status, feature list, evidence, and notes. Symbolic versions such as `latest`, ranges, and unreviewed floating branches are rejected. Each artifact's version must exactly match its dependency version.

Artifacts declare an HTTPS URL, per-hop host allowlist, exact size where known, SHA-256 where known, format (`zip`, `tar.gz`, `file`), destination, strip/include rules, extraction budget, target platforms, and verification:

| Verification | Meaning | Enabled transaction |
|---|---|---|
| `verified` + `recomputed-sha256` | Payload downloaded; size and SHA-256 recomputed locally; evidence attached | Required for artifacts applicable to the enabled target |
| `publisher-reported` + `publisher-metadata` | Publisher supplied a digest, but the payload was not independently recomputed | Rejected when applicable to the enabled target |
| `unverified` | No acceptable payload-derived digest | Rejected when applicable to the enabled target |

A digest in publisher text is not independent verification. Source-file comparison can establish provenance but does not establish binary safety or Windows compatibility. Downloads reject credentials, fragments, insecure transport, unapproved redirect hosts, excess bytes, and truncated content. Extraction manually copies regular files, rejects traversal, links, devices, case collisions, encryption, and budget violations; `extractall` is not used.

`packageFiles` are small hash-pinned repository files; their manifest-relative sources must remain inside the extension directory and reject symlink/reparse components. The normal reviewed path requires reviewed status, while the explicit unverified exception keeps proposed status visible and enforces its declared acknowledgement choice. `adaptations` use the isolated `atlas-source-adaptation-v1` exact-replacement format with upstream commit and before/after hashes. They are not arbitrary patches or scripts. See `extensions/tubehaus/patches/README.md`.

## Lifecycle actions

All seven are mandatory fields:

- `install` and `update`: `artifact-transaction` listing exact artifact/package/adaptation IDs; data is always preserved. Enabled transactions download only artifacts applicable to the current target, require verified status for those artifacts and complete required-dependency coverage. The normal path requires reviewed files/adaptations; the owner-authorized unverified exception enforces its declared acknowledgement choice and leaves their proposed status explicit. An unverified artifact belonging only to another declared target does not block this target.
- `configure`: `environment-config`, an atomic Starter-environment JSON file under an approved root. Secrets cannot be written to it.
- `start`: `process-group-start`, one or more explicit argv processes in a named group. Executable, cwd, arguments, and environment use only approved templates and literal values.
- `stop`: `process-group-stop` for the same group. The Starter maps it to its own Windows Job Object; catalog values never select arbitrary PIDs.
- `healthCheck`: loopback HTTP(S) JSON, timeout/byte limits, no redirects, and an exact expected field/value. Its port must be declared.
- `uninstall`: `remove-program`, always preserves data by default. Data removal lists only declared persistent roots and requires an exact explicit phrase.

The helper stages downloads and extraction, verifies everything before swapping, maintains receipts, and rolls back program/configuration on failure. Existing non-empty program directories require a receipt and the update operation. Receipts record `verified`, `unverified-acknowledged`, or `unverified-owner-opt-in` according to the actual target/review state and policy. A future Starter still owns its own integration/supervision; the repository also provides a narrow native Windows foreground Job Object runner for the explicit opt-in, not a general process manager.

## Roots, paths, environment, and persistence

Only `${program}`, `${data}`, `${cache}`, and `${logs}` templates are recognized. Path templates must start with one root and cannot traverse, use absolute/drive paths, backslashes, alternate data streams, reserved Windows device names, or extra templates. Argument/environment strings may contain literal spaces and shell metacharacters; they remain single argv/environment values and are never evaluated by a shell.

The Starter supplies four absolute, separate, non-nested roots. Existing symlink roots and manifest-controlled symlink/reparse components are rejected. Program files must not be declared as persistent user data.

`environment.variables` records values, requiredness, descriptions, and secret status. `environment.secrets` lists secret names; their values are `null`. Required secrets fail planning until supplied in memory. Optional secrets are omitted when absent. Possible credential material in non-secret values is rejected.

`persistence.locations` must include `data`, `cache`, and `logs`, each preserved by default. Uninstall's optional data-removal list must include `${data}` and may contain only declared persistent locations.

## Ports, admin, integrations, and trust

Every port declares number, host, protocol, requiredness, exposure (`loopback`, `lan`, `public`, `disabled`), and notes. Loopback requires a loopback host. LAN/public notes must address firewall and authentication. Health/proxy ports must be declared. Documentation links require HTTPS; local links require loopback HTTP(S).

`security.administratorRequired` is a truthful declaration, not a way to hide elevation. `shellCommandsAllowed` is always false. `security.trustReview` is `proposed` or `reviewed`; the normal installable path requires reviewed status, at least two genuine reviewers, and evidence. The explicit unverified exception permits proposed status under its declared owner policy and never relabels it reviewed. Reviewer names alone are not a substitute for an actual review record.

`integration.links` describes documentation/local endpoints. `integration.reverseProxy` is optional and, when present, references a reviewed package file, loopback listen/upstream URLs, declared ports, and disables the admin API. Optional does not mean tested.

## Install gate

`assert_installable()` always requires installable status, a declared exact OS/architecture target, evidenced compatibility claims, verified required dependencies and any selected optional dependencies, all mandatory actions enabled, at least one start process, complete target-specific required-artifact coverage, and recomputed-SHA-256 install/update artifacts.

For the normal reviewed path it also requires supported/passed target evidence, two-person reviewed trust, and reviewed package/adaptation transactions. For the explicit `unverifiedInstallation` exception it instead enforces the policy, refuses blocked/failed platforms, and permits proposed package/adaptation/review metadata without changing it. When `acknowledgementRequired` is true or omitted, missing or wrong phrases fail with `UNVERIFIED_INSTALLATION_ACKNOWLEDGEMENT_REQUIRED` before transport or installation writes. When it is false, the phrase check is skipped and the receipt records `unverified-owner-opt-in`. TubeHaus currently uses the latter owner-recorded form; it is not `supported` and its clean Windows 10/11 target remains `not-run`.
