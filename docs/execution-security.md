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

## Candidate transport (implemented; live synthetic validation recorded)

`investigator/sandbox_policy.py` defines the fixed profile. `investigator/sandbox.py` verifies the local daemon and immutable image, stages bounded input over stdin, starts one named container, checks process state, parses the guest envelope and verifies removal using the labeled inventory. `sandbox_guest.py` is fixed controller code executed only within the candidate guest. The controller never runs the witness on the host if this route fails.

The operator must provide a trusted Python 3.12+ Linux image with `/usr/local/bin/python`, no declared volumes and no embedded credentials. The separate Node candidate profile additionally requires `/usr/local/bin/node` at version 24.12 or newer. The ID is a locally available immutable Docker image ID, not a tag or remote registry reference. The image is never automatically downloaded. The Docker daemon is trusted, must be dedicated to these jobs, and reachable via `unix:///var/run/docker.sock`. A missing runtime or unsupported resource capability fails preflight. No production deployment yet.

If cleanup cannot be verified, stop using that worker. The durable pending journal and independent operator reconciliation described below prevent silently proceeding after ambiguous creation or controller exit. The operator must establish daemon quiescence before applying recovery.

## Work breakdown

1. Record threat model and acceptance gates.
2. Bound process output, time, cancellation and process-group cleanup for the trusted runner.
3. Harden snapshot validation and record canonical dependency/input manifests.
4. Add a typed runtime adapter and a native Node 24 TypeScript witness; preserve old report compatibility.
5. Implement a fail-closed gVisor Docker policy and execution adapter that uses only operator-approved immutable images.
6. Exercise lifecycle, denial and compatibility cases; document how to run real isolation tests on a dedicated Linux worker.

Each slice receives focused regression tests, documentation, and its own commit before the next slice. The runtime profile remains **experimental and not approved for untrusted or hosted use** until real isolation gates succeed. Command-construction/mocked tests are not independent security validation. Docker and runsc are unavailable in this workspace; do not report skipped live tests as passes.

## Dedicated-worker validation runbook

Use a disposable, dedicated Linux worker with current Docker and gVisor, no production credentials or other workloads. Provision/verify a credential-free Python 3.12+ runtime image out of band (no untrusted Dockerfiles). Check the actual runsc registration and daemon limits per official documentation linked above. Never enable this path on a production application server.

```sh
# Use the actual already-provisioned immutable image ID.
export PROJECTX_LIVE_SANDBOX_IMAGE_ID="$(docker image inspect --format '{{.Id}}' <operator-approved-image>)"
python -m unittest investigator.tests.test_sandbox_live -v
python -m investigator.demo --sandbox-image-id "$PROJECTX_LIVE_SANDBOX_IMAGE_ID" --output .projectx/candidate-demo.json
```

The included suite checks real two-commit differential evidence, a random synthetic host sentinel and environment variable, socket absence, UID, network interfaces, file descriptor limits, root write denial, bounded stdout and timeouts. Every execution checks cleanup. It is skipped unless explicitly configured. Record observed results, worker OS/runtime versions and image provenance; a failure is a blocker, not an invitation to disable isolation.

**Remaining security acceptance gates:** verify release image provenance, independently review the sandbox escape surface and evidence authenticity, establish production resource benchmarks and a deployment-specific threat model. The measured resource controls, isolated Node and narrow offline dependencies are covered by synthetic live probes (see [validation checkpoint](phase2-validation.md)); the stopped-orphan controller exit and planned daemon restart probe passed separately. Do not run destructive stress tests on an application host. No claim of multi-tenant security, forensic evidence authenticity or production readiness.

If a job aborts with quarantine error, stop scheduling. Inspect the dedicated daemon's labeled inventory and reconcile only known ProjectX disposable jobs under operator control. Never delete unrelated containers. A live-probe pass does not automatically change `experimental_unverified`. Approval requires a documented review of *all* gates.

### Dedicated dual-runtime validation image

`infra/runsc/Dockerfile` copies only the Node binary from the operator-resolved Node base into the compatible Python Bookworm base. Both base image references should be immutable registry digests. The build verifies both executables; the run profile must receive the resulting *local image ID*. No repository source, credentials or npm installs enter the image. `infra/runsc/provision-ci.sh` is explicitly limited to a GitHub-hosted disposable ProjectX feature-branch job, logs both upstream digests and the resulting image ID, and installs the signed gVisor distribution on that VM only. It refuses to modify other environments.

The real isolated Node differential and verified offline package fixture have passed on the dedicated worker. See [validation checkpoint](phase2-validation.md) for observed results; this does not establish general containment.

### Measured resource and egress probes

The dedicated suite now exercises the worker's own listening TCP endpoint (positive host control, denied guest connection), the 16 MiB /tmp, 160 MiB /work and 8 MiB /dev/shm bounds with capped synthetic writes, and up to 70 short-lived child processes with required denial/cleanup. It observes an active candidate's actual Linux cgroup-v2 CPU, memory, swap and PID controls via its host PID and container-specific path, then cancels the running job and verifies cleanup. These measurements are stronger than inspecting requested flags but are not an escape audit or a destructive OOM benchmark. The cgroup-v2 probe fails unsupported workers rather than guessing. Run only on a disposable dedicated worker and do not record success unless the real suite passes.

### Durable single-worker recovery

A dedicated worker uses `~/.projectx/runsc-worker` by default; set `--sandbox-state-dir` to a persistent private directory if required. Every controller for that daemon must use the same directory. The controller takes an exclusive lease and records a durable pending intent before create, then records the immutable container ID before start. An unsuccessful or ambiguous create or unverified cleanup quarantines the worker. Never change directories to bypass quarantine.

Stop scheduling and establish that outstanding daemon create requests have settled. Inspect the private state and the dedicated daemon, then use the independent operator CLI:

```sh
python -m investigator.reconcile --state-dir ~/.projectx/runsc-worker
# Only after the operator verifies quiescence and the expected identity:
python -m investigator.reconcile --state-dir ~/.projectx/runsc-worker --apply --confirm-daemon-quiescent
```

The first command does not remove anything. The second verifies the daemon identity, matches only the journaled labeled container, removes by full ID, checks its absence, and then clears the durable intent. Never run broad label-based deletion. Changed daemon identity, conflicting container identity or invalid state requires investigation; do not manually discard the record merely to get another job running. This protocol assumes a trusted local daemon and private operator-owned persistent filesystem, not multiple independently configured schedulers. The real disposable CI probe verified a stopped orphan after controller exit and a planned Docker service restart, exact reconciliation, clean inventory and a subsequent successful witness. It does not prove behavior after active-container daemon crash or host power loss.
