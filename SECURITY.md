# Security policy

The extension catalog is untrusted input until schema/semantic validation, artifact verification, trust review, and exact-target testing are complete. See [docs/security.md](docs/security.md) for the full trust model and known TubeHaus risks.

Helper/manifest contract version: `1.2.0`; separate catalog schema: `1.0.0`. TubeHaus `0.2.2` is available through the repository owner’s explicit unverified opt-in without typed acknowledgement, as separately requested by the owner. Windows support remains unverified, independent review is incomplete, and clean Windows 10/11 acceptance has not run. Real Windows CI execution is scoped evidence, not a support claim. The exception does not bypass payload hashes, transaction safeguards, loopback restrictions, or blocked/failed-target refusals and does not authorize other extensions or optional helpers.

Do not report credentials, private user data, or sensitive exploit details in a public issue. Use GitHub private vulnerability reporting if enabled by the repository owner; otherwise use the maintainer contact channel listed on the GitHub profile. Include the exact commit, schema/manifest version, affected target, reproduction steps, and redacted logs. Do not ask users to post tokens or private configuration.
