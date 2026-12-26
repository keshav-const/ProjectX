# Phase 2: execution security and release gates

## Scope and threat model

The source tree and witness can contain arbitrary executable code. The orchestration host, its Git acquisition process, Docker daemon, operator-selected runtime image and ProjectX runner are trusted infrastructure. This phase does **not** expose execution through Next.js or a public API. A local Git repository must be acquired by a trusted operator; arbitrary Git configuration, hooks or network cloning are not supported inputs.

| Threat | Candidate control | Release gate |
| --- | --- | --- |
| Host file or credential access | Explicit gVisor `runsc` runtime; no host bind mounts, Docker socket, environment secrets or credentials; fixed non-root UID | Sentinel file and environment must be inaccessible from guest |
| Network exfiltration | No network namespace external interface; no dependency downloads | Guest cannot reach a controlled network endpoint |
| Resource exhaustion | CPU, memory/swap, PID, tmpfs, shared-memory and wall-clock limits; bounded streams | Bounded synthetic flood, child-process and timeout probes; no leftovers |
| Malicious archive | Immutable Git snapshot; bounded file count/bytes, regular files only, validated paths; no links | Traversal, links, oversized and duplicate paths rejected |
| Fake evidence | Strict structured-result parsing and deterministic differential comparison; label untrusted guest evidence | Invalid or absent result cannot produce a confirmed verdict |
| Supply chain | Trusted locally provisioned image by immutable image ID, never pull during execution; no dependency installs | Image ID and runtime configuration recorded; image provenance checked by operator |
| Leaked work | One disposable container per attempt, explicit cleanup and fail closed on unverifiable cleanup | Cancel, timeout, startup failure and normal completion leave no container |

A valid-looking result from malicious guest code is **not** a cryptographic proof. ProjectX does not claim that a hostile witness cannot lie about its assertions. Future agent witnesses need independent review, content-addressed attestations and separate infrastructure trust. A sandbox is not an absolute guarantee against kernel, runtime or host configuration vulnerabilities.

## Backend selection

- **Candidate for this milestone:** Docker with explicit gVisor `runsc` on a dedicated, disposable Linux worker. gVisor interposes a separate application kernel; Docker exposes resource and network policies. Never silently fall back to ordinary Docker.
- **Plain subprocess / bubblewrap:** useful for trusted local development or additional defense, not our hosted isolation boundary. In this workspace bubblewrap cannot initialize its isolated network namespace.
- **Firecracker microVM:** stronger machine-level isolation architecture, but KVM, image building and lifecycle operations add complexity. Revisit for multi-tenant workers.
- **Managed sandbox (e.g. E2B/Daytona):** reduces operations, but requires service credentials, provider-specific limits and cost validation. Keep adapter boundaries so adoption remains possible.

References for the candidate profile: [gVisor security model](https://gvisor.dev/docs/architecture_guide/security/), [gVisor overview](https://gvisor.dev/docs/), [Docker resource constraints](https://docs.docker.com/engine/containers/resource_constraints/), [Docker run flags](https://docs.docker.com/reference/cli/docker/container/run/), [none network driver](https://docs.docker.com/engine/network/drivers/none/).

## Work breakdown

1. Record threat model and acceptance gates.
2. Bound process output, time, cancellation and process-group cleanup for the trusted runner.
3. Harden snapshot validation and record canonical dependency/input manifests.
4. Add a typed runtime adapter and a native Node 24 TypeScript witness; preserve old report compatibility.
5. Implement a fail-closed gVisor Docker policy and execution adapter that uses only operator-approved immutable images.
6. Exercise lifecycle, denial and compatibility cases; document how to run real isolation tests on a dedicated Linux worker.

Each slice receives focused regression tests, documentation, and its own commit before the next slice. The runtime profile remains **experimental and not approved for untrusted or hosted use** until real isolation gates succeed. Command-construction/mocked tests are not independent security validation. Docker and runsc are unavailable in this workspace; do not report skipped live tests as passes.
