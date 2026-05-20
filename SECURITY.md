# Security Policy

Gauntlet's whole job is to safely execute untrusted code. We take vulnerabilities seriously.

## Supported versions

This is an early-stage project; security fixes target `main`.

## Reporting a vulnerability

**Do not open a public GitHub issue.** Instead:

- Open a [private security advisory](../../security/advisories/new) on this repository, or
- email the maintainer with a description and reproduction steps.

Please include:

- The threat model class (one of the rows in [`THREAT_MODEL.md`](./THREAT_MODEL.md), or "new").
- A minimal sample submission that demonstrates the issue.
- The expected vs. observed behavior (what the sandbox should have prevented, and what actually happened).

Expect an acknowledgement within 72 hours.

## Scope

In scope:

- Container escape: any technique that lets a submission affect the host or another container.
- Sandbox bypass: a submission that ignores the resource limits (`pids`, `memory`, `cpus`, `read-only`, `--network none`).
- Seccomp evasion: a syscall reaching the kernel that's listed as denied in `sandbox/seccomp/default.json`.
- Information disclosure across submissions or across tenants.
- Privilege escalation within the sandbox (UID 0, capabilities re-acquisition).

Out of scope for this project:

- 0-day kernel bugs not yet public — please disclose to upstream first.
- Side channels (Spectre, RowHammer). Mitigation is operator-side (single-tenant runner pods).
- Social engineering, physical attacks, attacks against the operator's CI provider.

## Disclosure timeline

We follow coordinated disclosure: report → fix → CVE if applicable → public advisory.
