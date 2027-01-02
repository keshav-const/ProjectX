# ProjectX decision log

The log is append-only by convention. Each accepted decision records **context, choice, alternatives, consequences and validation**. Proposed decisions are not claims of implemented capabilities. Supersede rather than erase prior decisions. Link major implementation changes to the corresponding entry.

## ADR-001 — Evolve ProjectX rather than start another reviewer

**Status:** Accepted · V2 milestone 1 · 2026-12-26

**Context:** V1 already has GitHub OAuth, repository analysis, specialist prompts, output schemas, token accounting, history, diff review and a Next.js UI. It reports model-generated hypotheses but does not establish runtime evidence.

**Decision:** Preserve V1. Add a distinct investigation path that produces a repeatable witness (test + pinned inputs + observations), not another generic coding assistant. Begin with a local backend regression witness. Keep the existing review and investigation evidence separately labeled.

**Alternatives:** Rewrite in Python (discard working UI/auth/history); add a sixth review agent (no experimental evidence); build a general autonomous coding agent (scope and verification risk). None addresses the immediate trust problem efficiently.

**Consequences:** Two closely related workflows temporarily coexist. The backend investigator is a separate Python module; the UI imports evidence. No live GitHub-issued reproduction jobs or automatic fixes yet. Build on a feature branch; no history rewrite or co-author trailers.

**Validation:** Existing TypeScript checks, focused tests, and a synthetic two-commit end-to-end reproduction.

## ADR-002 — Fail closed for incomplete AI reviews

**Status:** Accepted · implemented

**Context:** A failed specialist run was excluded from the average, and an empty category defaulted to 10. This could manufacture excellent scores and false improvements in historical trends. Files that failed to fetch could also silently reduce coverage.

**Decision:** Require valid scores from all scheduled specialist runs and at least one successful run in each required category. Incomplete reviews return an HTTP 502 with safe coverage counts (or file-fetch error) and no persisted numeric score. Existing issues explicitly read “AI finding · not reproduced.” Numeric scores remain review heuristics, not proof of correctness.

**Alternatives:** Zero for missing data (punishes provider failures); impute scores (invented data); nullable partial scores and coverage-aware trends (better long-term but requires coordinated schema/UI migration). The conservative gate is compatible with existing stored score shapes.

**Consequences:** Partial results are not saved; transient failures require retry. The existing file-selection cap and heuristic chunker remain unchanged and complete means complete *for the selected files*, not whole-repository correctness. Historical scores are not retroactively repaired; do not compare them as verified evidence.

**Validation:** Node tests cover complete, empty, missing category, invalid scores and partial-failure scenarios.

## ADR-003 — Immutable differential evidence before autonomous generation

**Status:** Accepted · implemented locally

**Context:** The same failure may be caused by a broken environment, import error or random flake. A failing test alone is not enough evidence of a regression.

**Decision:** Resolve two local Git refs to immutable commits, extract fresh Git archives for each attempt, and use the exact same operator-supplied unittest bytes (SHA-256 recorded). Require the known-good commit to pass repeatedly and the suspect commit to fail the same assertion repeatedly (fingerprint includes test, witness line and exception message). Other outcomes are inconclusive; if both pass, classify as not reproduced. Test setup errors/timeouts are not defect confirmations. Each observation has a commit, attempt, duration, result and bounded textual output. Preserve the original witness separately for replay.

**Alternatives:** LLM-as-judge only (unreliable); run one test on the suspect (no control); accept any nonzero exit code (confuses infrastructure errors and assertion failures); blind automatic patching (can mask the defect).

**Consequences:** Deliberate narrowness: requires two commits and a hand-reviewed witness; Python standard-library tests only, no dependency install or Docker yet. Archive may omit submodules or export-ignored files; unsupported links fail explicitly. The result proves only the tested behavior under the recorded local environment, not the root cause or entire project safety. No model can directly set the verdict.

**Validation:** Live local subprocesses across synthetic Git commits; positive and negative verdicts, repeated assertion signature, dirty checkout isolation, missing imports, timeout, trust gate and overwrite protection.

## ADR-004 — Local-only execution now; isolated worker later

**Status:** Accepted · local execution implemented; hosted sandbox deferred

**Context:** Repository code and generated tests are executable, potentially malicious inputs. A Next.js server must never execute them on its own host. Docker is not available in the current environment.

**Decision:** A deliberately explicit, trusted-local CLI on Linux/macOS using Python ≥3.12, subprocesses with no shell, temporary snapshots, minimal environment, timeout and bounded report excerpts. No network/API route runs arbitrary code, no repository cloning from the browser, no automatic dependency installation, and no secrets forwarded by the investigator. The local CLI does **not** enforce filesystem/network confinement and is not a security sandbox. Require operator acknowledgement and use only trusted commits/witnesses.

**Alternatives:** Arbitrary commands in server routes (unsafe); Docker directly with privileged containers/host mounts (unsafe); managed isolated sandbox or microVM (appropriate hosted next stage but requires setup and security validation); pytest/Celery immediately (unnecessary dependency for first proof). Python stdlib suffices for the first witness adapter.

**Consequences:** POSIX local development only, no hosted multi-tenant execution. Process output on disk is not hard-capped, only report excerpts are; untrusted workloads are out of scope. No broad network or disk security claim. Subsequent execution backend must enforce CPU, memory, disk, process-count, wall-clock, network and credential policies independently of model output.

**Validation:** Trust-gate tests, timeouts, separate fresh archive per run. Hosted security tests are mandatory before any public execution endpoint.

## ADR-005 — Keep existing web stack, use a separate Python investigation engine

**Status:** Accepted · implemented boundary

**Decision:** Next.js/TypeScript + existing Auth.js/MongoDB remain the control/UI plane. Python provides the experiment engine and future AI tool adapters. This milestone uses no additional Python packages and no new persistent database. Evidence is a versioned JSON artifact; browser parsing recomputes verdict consistency without uploading content. Local report import is not signed or authenticated.

**Alternatives:** Full stack migration to FastAPI/PostgreSQL (cost and regressions); all-TypeScript engine (viable and familiar but Python offers strong future evaluation/testing libraries); direct Python/Node process coupling on Vercel (unsafe and awkward); persist arbitrary logs in MongoDB immediately (privacy and retention risk). Defer service integration until the execution boundary is designed.

**Consequences:** Cross-language contract tests matter. Local report viewer validates shape and attempt identities; this is syntactic and logical validation, not proof of provenance. Build-time model initialization is deferred so the offline report viewer needs no model credentials.

**Validation:** Node report parser tests and Python engine tests; open an actual generated report using the Investigations UI.

## ADR-006 — Hosted investigation API and execution infrastructure (proposed)

**Status:** Proposed, not implemented

**Context:** For GitHub issue → AI-generated witness → execution, investigations will outlive HTTP requests and must survive retries and worker failures safely.

**Candidate design:** FastAPI service with Pydantic versioned contracts; separate durable job state and queue (Redis + Celery is a candidate), existing MongoDB for product state, artifact storage with content hashes and owner checks, sandbox adapter (managed microVM/isolated VM, or rootless sandbox subject to threat model), OpenTelemetry spans. Use single-agent bounded planning and explicit tools before adding specialist agents. Add signed GitHub App webhooks with least privilege and commit-pinned source acquisition.

**Alternatives to evaluate:** BullMQ with a TypeScript control plane; Temporal for durable workflow semantics; PostgreSQL for transactional job state vs MongoDB; E2B/Daytona vs self-hosted microVM; TypeScript compiler API vs Tree-sitter for cross-file indexing; hosted vs local embeddings. Measure operational cost, recovery semantics, security and latency before accepting. Do not add frameworks solely for ATS keywords.

**Acceptance gates:** Authenticated job ownership; no arbitrary host execution; immutable snapshots and witness manifests; bounded resource usage; cancel/retry/idempotency; signed or server-owned evidence; independent verifier; benchmark on held-out public issues with no future-fix leakage.

## ADR-007 — Benchmark first, then expand scope (proposed)

**Status:** Proposed

Start with Python and TypeScript backend unit/integration regressions rather than browser testing, every language or autonomous fixing. Build a held-out corpus of real issue/commit pairs plus synthetic seeded defects; prevent the planner from seeing future fixes. Track reproduction success, false confirmations, inconclusive rate, median cost/time and user acceptance. Compare deterministic baseline, single LLM planner and bounded iterative agent. Avoid measuring code quality by number of AI findings. Keep automatic patches opt-in and require the same witness to pass plus existing regression checks.

## ADR-008 — Explicit gVisor isolation candidate and incremental Phase 2 delivery

**Status:** Accepted for implementation and evaluation; not approved for hosted/untrusted use · milestone 2

**Context:** A subprocess is not an isolation boundary, and a successful differential test is meaningless if inputs can escape or mutate the host. Docker/runsc are unavailable here; bubblewrap network namespace creation failed. The owner requested small, independently validated commits rather than a single end-of-day batch.

**Decision:** Build an offline, disposable runtime adapter for a dedicated Linux worker using Docker with explicit gVisor `runsc`, non-root execution, no host mounts or network, immutable operator-provisioned images and bounded resources. Do not run untrusted code on the current host, install untrusted dependencies, automatically pull images, or silently fall back to native containers. Split the milestone into the independently testable slices in [execution security](docs/execution-security.md).

**Alternatives:** Ordinary Docker offers a weaker shared-kernel boundary; bubblewrap is a useful defense-in-depth option but unavailable here and not our chosen hosted boundary; Firecracker offers VM isolation with additional infrastructure; managed sandbox providers reduce operations but add external dependencies and cost. A subprocess-only design does not satisfy the threat model.

**Consequences:** Runtime support is deliberately narrow. No hosted execution endpoints; all live security gates require a suitable disposable Linux worker. The trusted local runner remains explicitly opt-in. A guest's structured output is observation data, not a signed attestation.

**Validation:** Document the threat model, verify availability without running repository code, test policy/validation/lifecycle independently, and require actual runtime security probes before enabling untrusted use. See linked primary documentation and acceptance gates.

## ADR-009 — Bounded streaming process control

**Status:** Accepted · implemented for trusted local execution

**Context:** Phase 1 redirected stdout and stderr into temporary files and truncated excerpts after completion. A noisy subprocess could fill disk first; ordinary children could also survive a successful parent exit.

**Decision:** Use nonblocking POSIX pipes and a selector to drain both streams concurrently. Keep a 12,000-byte tail per stream, limit combined emitted output to 256 KiB, kill the process group on timeout, cancellation, excess output or completion, and reap the leader. Output-limit and cancellation attempts are errors, never assertions. Expose a cancellation callback for later job orchestration.

**Alternatives:** `communicate()` risks unbounded memory; disk redirection risks unbounded disk; threads add thread shutdown complexity; async event loop is reasonable when a service exists but unnecessary for the synchronous CLI. Group cleanup does not replace container-specific cleanup and cannot contain detached hostile descendants.

**Consequences:** Output-limited jobs are inconclusive; no complete log is retained in this mode. The POSIX local runner is still *trusted only*. Docker commands will need a separate lifecycle cleanup step.

**Validation:** Real synthetic subprocess tests for both streams, flood limit, timeouts, pre-start and mid-run cancellation, and pipe-holding ordinary children; differential regression tests verify stopped attempts cannot confirm a bug.

## ADR-010 — Prevalidated, content-addressed source snapshots

**Status:** Accepted · implemented

**Context:** The old runner created an archive per attempt and checked its byte size only after Git finished writing. Archive paths, duplicate members and dependency identity were not independently recorded.

**Decision:** Stream each resolved commit's Git tar archive into an operator-owned exclusive temporary file with a hard 64 MiB cap and 30-second deadline. Validate before extraction: regular files/directories only, at most 10,000 members, bounded extracted size, no links/sparse files/path traversal or case/Unicode-normalized path collisions. Reuse those exact bytes across attempts while extracting into a fresh directory each time. Record SHA-256, byte/file counts and hashes of recognized root lockfiles/manifests in `input_manifests`.

**Alternatives:** A working directory copy includes dirty/untracked content; a full Git clone includes repository metadata and unnecessary history; archive-per-attempt wastes work and weakens input identity; installing dependencies via npm/pip in the worker introduces network and supply-chain risks. This is a provenance manifest, not dependency resolution.

**Consequences:** Case-colliding trees, linked artifacts and large repos are explicitly rejected; submodules/export-ignore remain Git archive limitations. Only recognized root dependency descriptors are hashed separately (all archived files are covered by the archive digest). No dependencies are installed. Reports without the additive manifest remain legitimate Phase 1 reports. Archive failure is a preflight failure, not a confirmed result.

**Validation:** Synthetic duplicate/traversal/link/collision/size/count cases and live differential tests verify exact Git archive hashes and fresh snapshots.

## ADR-011 — Narrow native TypeScript runtime and report schema 1.1

**Status:** Accepted · implemented for trusted local execution

**Context:** TypeScript backend defects are a priority, but running project-supplied package scripts or installing dependencies is incompatible with an offline first adapter.

**Decision:** Use a fixed runtime adapter contract. Python continues to select one unittest method; Node 24.12+ runs one explicitly selected exported `test_*` function from a standalone `.mts` witness via native erasable TypeScript and `node:assert/strict`. Await the function; a strict AssertionError with a witness stack frame yields a stable signature. Import/setup failures and unknown exports are errors. Runtime version is probed once, fixed harness commands are not selected by the model, and schema 1.1 records runtime and input manifests. Viewer accepts schema 1.0 reports without trusting unknown additive fields.

**Alternatives:** Vitest/Jest/tsx support broader code but require package resolution, test-discovery configuration and dependency installation; `node --test` supports test files but a filter alone can accidentally select zero/multiple tests and TAP interpretation requires another contract. We deliberately select a single exported async function instead of claiming compatibility with arbitrary Node test suites. See [Node native TypeScript documentation](https://nodejs.org/learn/typescript/run-natively).

**Consequences:** No tsconfig path aliases, JSX, enum transforms, type checking or npm install. Use native ESM-compatible `.mts`/`.ts` files and standard-library imports. No assertion in module setup can be classified as a reproduction. A trusted witness must await its asynchronous work, use assertions and not simply return a boolean. This is not yet an isolated Node runtime.

**Validation:** Actual two-commit TypeScript test with async witness, unselected function, setup failure, top-level assertion and invalid selector; report tests for v1.0/v1.1 compatibility and manifest/runtime validation; TypeScript check and focused lint.

## ADR-012 — Immutable, deny-by-default Docker/runsc policy

**Status:** Accepted for experimental candidate · policy and unit tests implemented; live enforcement not verified

**Context:** A general Docker wrapper with user-provided arguments, mutable images or fallback to runc undermines the isolation boundary.

**Decision:** Require an operator-provisioned local SHA-256 image ID, Linux daemon with registered runsc and resource capability flags, no image-declared volumes, and a fixed creator profile. No shell, user-selected entrypoint, host mounts, forwarded host credentials, devices, runtime fallback or image pulls. Explicit network-none, non-root UID, dropped capabilities, no-new-privileges, read-only root, limited tmpfs/shared memory, one CPU, 512 MiB memory and swap ceiling, 64 PIDs, file descriptor/core limits, no daemon log file and no restart policy. Assign random container names and a reconciliation label. The policy reports `experimental_unverified` rather than claiming a security guarantee.

**Alternatives:** Docker tags drift; repository Dockerfiles and arbitrary arguments are code/config execution; Docker's default runtime shares the host kernel; unbounded logs exhaust disk. Provisioning a known image out of band is simpler than building from repository dependencies. Provider API and real daemon validation remain separate from policy construction.

**Consequences:** Only controlled Python images with the expected Python executable are accepted initially. This requires a correctly configured dedicated daemon; registering a runtime name alone does not prove what it runs. Guest environment refers only to the trusted image and fixed explicit values, so the image itself must contain no secrets. Resource settings require a real worker test.

**Validation:** Unit tests reject mutable/invalid image references, missing daemon limits and runsc, mismatched images and image volumes, unsafe selectors/names; inspect fixed flags. See [security gates](docs/execution-security.md).

## ADR-013 — Staged stdin transport and verified disposal

**Status:** Accepted · candidate transport implemented and mocked lifecycle tests passed; live Docker gates pending

**Context:** Mounting a developer checkout or socket gives executable code access to host resources. Killing a Docker CLI process alone does not prove the daemon stopped its container.

**Decision:** Stage exactly four fixed, regular-file tar members (validated source archive, witness, trusted harness and bounded process helper) over attached stdin; the Python bootstrap is fixed controller code, not model output. Create first, then attach/start by generated name. The guest unpacks in bounded tmpfs and runs the witness with a minimal environment. Controller checks daemon/image identity before sending inputs, constrains CLI output and elapsed time, checks stopped/clean exit state, and parses a bounded JSON observation. Always explicitly remove the unique container and inspect the labeled inventory even on timeout, cancellation, failed create or malformed result. Unverifiable cleanup raises a distinct quarantine error, not a normal failed test. Use a fresh Docker client config and explicit local Unix socket, never inherited Docker context or credentials.

**Alternatives:** Host bind mount exposes host files; copying files into an existing writable container undermines the read-only profile; an arbitrary shell launch expands injection surface; `run --rm` alone does not verify cleanup on ambiguous failures. Stdin staging is portable without host mounts. A reconciler on a real dedicated worker is still needed for controller crash/daemon races.

**Consequences:** Candidate only; no remote daemon, external registry pull, Node guest, dependency installation or hosted route. The bootstrap and guest output are not an independent attestation. A cleanup error must stop investigations on that worker; container labels support manual reconciliation after crashes. The inner witness deadline and bounded outer startup/transfer deadline are distinct. Live enforcement and attach behavior have not been tested in this environment.

**Validation:** Mocked Docker commands check the actual ordered preflight/create/start/inspect/remove/list lifecycle, bounded payload contents, missing Docker/runsc, failed create, timeout/cancellation, OOM, malformed JSON and cleanup failure overriding success. No mocks are presented as live containment tests.

## ADR-014 — Explicit experimental backend selection and evidence labeling

**Status:** Accepted · candidate integrated into the trusted CLI; live verification pending

**Context:** The candidate transport needs to participate in differential investigations rather than exist as an unused utility. A report must not imply validated containment merely because the provider was selected.

**Decision:** Add an optional `--sandbox-image-id` to the existing CLI; require the same explicit trust acknowledgment even in candidate mode until the actual isolation gates pass. Only Python is accepted in this mode; the native TypeScript adapter remains trusted local. For each pinned attempt, call the candidate provider, never host fallback. Report the policy profile, image ID, guest runtime version and explicit `experimental_unverified` status. A guest runtime version mismatch changes the attempt to error (inconclusive). Cleanup/preflight failure aborts the entire investigation rather than continuing on an unsafe worker. The client viewer labels the result as a candidate, verifies its schema, and never marks isolation as validated.

**Alternatives:** Automatically selecting Docker if available is opaque and risks fallback; marking every guest report as secured would overstate evidence; a second standalone CLI duplicates differential logic; an arbitrary backend URL increases the trust and SSRF surface. The chosen optional local image selector is narrow and explicit.

**Consequences:** Known synthetic/trusted fixtures only, no public job API, no Node guest yet. A candidate's valid observation is not proof that the worker security controls were enforced; it is still possible for guest code to lie. Image/runtime provenance and measured isolation tests are separate acceptance gates.

**Validation:** Mocked candidate differential tests cover all four attempts, same-image/version evidence, version drift, cleanup abort and no host fallback; browser report parser rejects unsupported profile and inconsistent guest runtime metadata.

## ADR-015 — Reproducible demos and opt-in real-worker gates

**Status:** Accepted · local demos and live probe suite implemented; live tests skipped in current workspace

**Context:** Tests of a mock Docker daemon prove command orchestration, not operating-system containment. Development commits should be individually reproducible and small without inventing fake security results.

**Decision:** Provide deterministic Python and native TypeScript synthetic two-commit demos and optional candidate execution using the same known fixture. Add explicitly opt-in dedicated-Linux-worker tests for actual differential execution, host sentinel/environment/socket denial, guest UID/network-interface/root-write/file-descriptor invariants, witness timeout and output-budget cleanup. Default discovery skips live tests unless an operator sets a verified local image ID. Preserve experimental labeling even if these initial tests pass. Record the remaining independent CPU/memory/PID/disk/controlled-egress, cancellation and crash-recovery gates before sandbox approval. Commit each coherent tested slice with corresponding documentation; publish and verify it before the next slice.

**Alternatives:** Always trying Docker in CI is environment-dependent and risky; treating mocked tests as isolation proof is misleading; a single large commit obscures independently reviewable behavior; splitting solely by line count creates broken intermediate states. Use synthetic, bounded fixtures rather than external repositories for the first real validation.

**Consequences:** A suitable dedicated Linux runtime is still needed to run the live probes. Live test success is necessary but not sufficient for public/untrusted use; actual resource/egress tests and worker reconciliation remain mandatory.

**Validation:** Run local Python/Node demos and parse actual v1.1 evidence; run Python/Node suites and production build. The live probe suite reports explicit skips without the environment variable. See execution runbook and roadmap.

### Phase 2 validation checkpoint

The observed results, commit sequence, existing lint debt and remaining security blockers are recorded in [docs/phase2-validation.md](docs/phase2-validation.md). Local tests and production build passed; the live-worker suite was skipped, not passed. ADRs 008–015 do not authorize untrusted or hosted execution.

## ADR-016 — Runtime-specific isolated TypeScript candidate

**Status:** Implemented candidate; dedicated-worker containment not yet validated.

**Context:** Native TypeScript ran only on the host in the earlier Phase 2 changes. A sandbox-selected job must not depend on or invoke a host Node interpreter. Guest version drift and profile mismatch invalidate differential evidence.

**Decision:** Keep the bounded Python controller and guest bootstrap. Add a separate `docker-runsc-offline-node-v1` policy identifier and a fixed profile selection (`python-unittest` or `node-typescript`). Both use the same immutable image requirement and deny-by-default container resource flags. The Node profile stages `witness.mts`, `harness-node.mjs`, source tar and the bounded process helper. Inside the guest only, probe fixed `/usr/local/bin/node`, require Node 24.12+, move the witness beside the extracted checkout, and call the single selected exported function via the native harness. Use the actual guest version in every observation; no host runtime probe, no fallback. Maintain v1.1 backward compatibility but require the reported profile to match the runtime.

**Alternatives:** A separate Node controller duplicates lifecycle and evidence logic; npm/Vitest installation introduces dependency execution and package resolution; transpiling on the host risks running project-controlled build tooling. A single controlled bootstrap isolates execution policy from language-specific test logic.

**Consequences:** The trusted runtime image must contain Python 3.12+ and, for the Node profile, Node 24.12+; no arbitrary Node flags, native addons, transpilation, or implicit downloads. Images and observations remain experimental. Guest bootstrap tests executed only original synthetic fixtures in temporary host directories; they prove the transport/parser semantics, not containment.

**Validation:** 31 focused Python tests passed (including actual synthetic Python and Node bootstrap behavior), 15 Node report/scoring tests passed and TypeScript typecheck passed. Verify the real Node profile on a dedicated runsc worker before using untrusted code.

## ADR-017 — Ephemeral live-worker provisioning with observed image provenance

**Status:** Provisioning recipe and live Node differential probe implemented; execution pending an authorized dedicated runner.

**Context:** The current workspace has no Docker/runsc or adequate namespaces, and attempting privileged installation here is inappropriate. A faithful test needs a separate Linux VM, both runtime interpreters, and a traceable image.

**Decision:** Use a controlled multi-stage image from operator-resolved Python 3.12 Bookworm and Node 24 Bookworm Slim registry digests. Copy the Node binary into the Python base; do not copy product source or install project dependencies. Provision from signed official gVisor APT packages on a disposable GitHub-hosted VM, record runsc version, source registry digests and final immutable Docker image ID, build with network disabled for Dockerfile commands. The provisioning script fails immediately outside the authorized CI repository/branch/host type. Trusted base tags are resolved during provisioning only; the runtime never uses tags or pulls images. Add actual isolated Node differential to the opt-in probe suite.

**Alternatives:** Installing Docker or gVisor on this restricted workspace would cross the environment boundary; a user-provided long-lived worker is possible but requires separate access/operations; a managed provider adds credentials/cost. Separate language images avoid extra software for Python but duplicate bootstrap provisioning. One candidate dual-runtime image simplifies initial tests; a smaller approved production image per runtime may follow.

**Consequences:** The image is experimental and not a signed/pinned production release. Base digests recorded by each validation run permit repeatability; moving provisioning tags may resolve differently on later runs. No secrets, private repo content or arbitrary user code in CI. No cloud account or paid runner provisioned.

**Validation:** Shell syntax checked, provisioning correctly refused to run in this workspace, and live test discovery reports skips when the image is absent. The real run must be observed separately. See [gVisor installation](https://gvisor.dev/docs/user_guide/install/) and [Docker multi-stage builds](https://docs.docker.com/build/building/multi-stage/).

## ADR-018 — Credential-free live validation workflow

**Status:** Workflow prepared for the feature branch; verify GitHub acceptance and actual job outcome before claiming security validation.

**Context:** The prior mock/temporary-directory tests cannot establish real gVisor enforcement. ProjectX is public and can use a standard ephemeral Linux GitHub-hosted runner rather than a persistent, privileged application host.

**Decision:** A branch- and path-filtered GitHub Actions job runs only on `keshav-const/ProjectX:projectx-v2` pushes, never on untrusted PRs. Fetch the exact public commit without an access token, give the job zero repository token permissions, use the guarded provisioning script, execute the real synthetic suite and check the labeled inventory. Set a bounded job timeout and concurrency group. No private repositories, secrets, generated AI code, or production infrastructure. Do not assume GitHub permits a connector to create or update workflow files.

**Alternatives:** A protected manually operated Linux VM is equally valid, but requires operator access. A workflow on default branch or PRs unnecessarily exposes privileged test commands to unrelated events. Using the existing public source URL avoids adding a third-party checkout action or leaving credentials in Git config.

**Consequences:** Workflow runs are environment-specific, and initial failures are useful evidence. Even passing these probes does not certify multi-tenant isolation. If GitHub rejects workflow modification, keep a copy as an activation template and require the owner to install it through their authorized workflow-editing path.

**Validation:** YAML structure and scripts checked locally. Job logs and final conclusion must be inspected, not inferred from the commit.

## ADR-019 — Narrow offline npm lock materializer rather than npm install

**Status:** Implemented and unit-tested materializer; guest integration is a separate slice.

**Context:** Third-party backend dependencies are useful for realistic Node tests, but running npm install or repository lifecycle hooks on either the controller or guest introduces build execution, network access, and mutable resolution. A registry URL is not a trust grant.

**Decision:** Accept only a bounded flat, mandatory root npm package-lock v3 graph. Root dependency declarations must match the lock root and all reachable entries must be exact-version registry packages. An operator-preloaded cache supplies `<SHA-512-hex>.tgz` files; verify compressed bytes against the lock's SHA-512 integrity, bound decompression, reject links, traversal, duplicates, colliding paths, vendored node_modules, unsupported graph entries, lifecycle scripts, bin links and native addons. Validate package manifests against locked identities and dependency declarations. Generate a deterministic regular-file node_modules tar with normalized metadata; cap 32 packages, 2,000 files, 8 MiB staged tar and 4 MiB per compressed tarball. Record bundle digest, lock digest and per-package SHA-512.

**Alternatives:** npm ci --offline still interprets npm resolution/configuration and may run scripts unless carefully disabled; pnpm stores links and complex layouts; bundling arbitrary prebuilt node_modules sacrifices a clear lock-to-byte check; broad package resolution is a separate product. This design intentionally refuses complex graphs, peer/dev/optional dependencies and workspaces rather than approximating npm.

**Consequences:** A small pure-JS dependency closure is supported, not arbitrary npm projects. SHA-512 integrity proves agreement with the commit's lock, not that a package is safe or registry-authorized; cache provenance is an operator responsibility. No download, shell, workspace package or script execution. Hard bounds may reject legitimate large packages.

**Validation:** Five focused unit tests passed for deterministic materialization, missing/altered cache, malicious archive/lifecycle/native/registry cases, dependency-free source and vendored node_modules rejection. The next slice transports this exact tar and proves a synthetic dependency import.

## ADR-020 — Transport and evidence for offline dependency closures

**Status:** Implemented for trusted isolated Node candidate; real runsc dependency probe added.

**Context:** A materializer alone does not make packages available to the isolated runtime. We must associate the exact dependency closure with each pinned commit and reuse it across repetitions, without staging arbitrary directories or enabling registry access.

**Decision:** Resolve both closures before any candidate execution. Add `--dependency-cache` only for isolated Node. Stage an optional fifth fixed member `dependencies.tar` (max 8 MiB); in the guest extract the controller-validated regular-file bundle under `/work/node_modules`, the common Node resolution ancestor of witness and checkout. No host bind, npm executable or package installation step. Each role's input manifest includes the exact bundle SHA-256, lock SHA-256, size/count and per-package name/version/SHA-512. Viewer validates this additive provenance only for the Node candidate profile and displays bundle identity. Repetitions share identical prepared bytes; changed lock can yield different closures for each commit.

**Alternatives:** Mounting the operator cache exposes host files; staging packages independently per attempt risks mutable inputs and duplicated work; extracting them to the source checkout changes pinned input data without an explicit manifest; NODE_PATH is unreliable for ESM. A sibling dependency tree preserves both original source and native ESM resolution.

**Consequences:** Dependency-free Node fixtures still work with no cache, but unsupported declarations or missing cache preflight fail rather than run partially. No packages are executed on the controller. The current materializer is limited to the narrowly defined npm v3 flat mandatory graph. Live evidence from the isolated dependency fixture is recorded separately from mocked/host-bootstrap tests.

**Validation:** 31 focused Python tests passed including actual synthetic guest bootstrap importing a verified package; 16 Node tests, typecheck and focused lint passed. The opt-in live suite now includes the synthetic package dependency/reproduction test.

## ADR-021 — Live controls: independent host cgroups and bounded guest probes

**Status:** Implemented live probes; run results must be observed before declaring any gate passed.

**Context:** A Docker HostConfig flag is requested configuration, not proof of host-kernel enforcement. Interface absence alone does not test a connection attempt. Testing a resource limit by unbounded stress is inappropriate.

**Decision:** Use the dedicated synthetic worker only. Establish a positive-control listening TCP socket on the worker's own Docker bridge address, then verify the candidate cannot connect to that exact endpoint. Attempt bounded sequential writes one MiB above each tmpfs/shared-memory budget and require ENOSPC. Attempt at most 70 small, short-lived child processes and require denial before they are all created, then kill/reap every child. While a controlled guest is actually running, inspect its Docker runtime, identify the actual host process's cgroup-v2 path, require that it belongs to the generated container, and read independently enforced `cpu.max`, `memory.max`, `memory.swap.max` and `pids.max`. Trigger active cancellation and verify labeled inventory is empty. The tests do not alter cgroup limits or contact arbitrary external targets.

**Alternatives:** Inspecting Docker configuration only misses runtime or kernel mismatches. A resource exhaustion benchmark with unbounded work can damage even shared CI; the bounded fixtures give direct, reviewable evidence. Measuring host cgroup controls is stronger than inferring quotas from noisy guest CPU timing. The cgroup-v1 environment would require a separate implementation; no fallback to guessed controls.

**Consequences:** This probe suite is for a disposable dedicated Linux cgroup-v2 worker, not the application host. Host kernel limit checks do not by themselves establish guest-visible PID enforcement or actual OOM response; the bounded child test is a separate behavioral gate. A failing/unsupported test remains a security blocker; do not relax limits to pass it. See [gVisor resource model](https://gvisor.dev/docs/architecture_guide/resources/).

**Validation:** Local opt-in discovery skips the new probes in the restricted workspace; real workflow outcome and logs must be reviewed. Explicit runtime and "no fallback" invariants remain unchanged.

## ADR-022 — Durable worker lease and independently recoverable pending container

**Status:** Implemented and locally tested; dedicated real-container recovery validation is a separate gate.

**Context:** A kill or crash between container creation and cleanup bypasses Python's finally block. Even an apparently failed Docker create can be ambiguous. In-memory locks or deleting all containers matching a label are insufficient.

**Decision:** Use an operator-owned mode-0700 state directory and one persistent lock file (POSIX flock) for the dedicated worker. Before sending create, durably record generated name, immutable image, runtime profile and daemon ID; after create, durably record the full container ID. Atomic replace and file/directory fsync make the intent survive a controller process crash. Start by immutable ID; on normal completion/remove, verify exact name and ID against labeled inventory. Keep the journal and refuse further work on all ambiguous creation responses or uncertain cleanup. An independent CLI defaults to dry-run, compares profile, daemon and container identity, and permits deletion of only the journaled container after explicit operator confirmation that scheduling and outstanding create requests have settled.

**Alternatives:** In-memory locking cannot survive a controller process crash; Docker's auto-remove does not solve uncertain creation or establish cleanup evidence; deleting every labeled container can destroy another worker's job. A distributed scheduler or database-backed lease is appropriate for a later multi-worker service, not a single dedicated candidate worker.

**Consequences:** All controllers for one daemon must share the same persistent state directory; operators must not bypass quarantine by switching directories. Local disk failure, replaced daemon identity, malformed state or unavailable inspection requires manual investigation. Operator confirmation is not an automated proof of daemon quiescence. The CLI is not exposed to user/agent code. This is not a multi-tenant queue or host power-loss certification.

**Validation:** Focused tests cover private permissions, exclusive lease, persisted record, failed and malformed create, ambiguous timeout, refusal to reschedule, dry-run and explicit apply; a separate live probe will verify recovery from a controller process exit on the disposable worker.

## ADR-023 — Real controller exit and daemon restart recovery probe

**Context:** Unit tests do not prove that Docker preserves the identity of an interrupted container or that independent recovery works across a daemon restart.

**Decision:** In the dedicated synthetic live suite a trusted child process writes a real pending intent, creates one stopped container, records its full ID and exits without cleanup. A fresh controller must refuse work, and the CLI dry-run must identify the exact orphan. Only the explicitly opted-in GitHub-hosted ProjectX feature-branch VM may restart Docker; confirm its original identity and stopped container survive. Apply reconciliation, verify the inventory is empty and execute a new synthetic witness successfully. No arbitrary workload or external service is involved.

**Alternatives:** A mock daemon restart cannot establish real inventory behavior. Abruptly killing a shared or production daemon is unacceptable. A planned service restart with a stopped fixture gives narrow, repeatable evidence without claiming active job or power-loss recovery.

**Consequences:** The live check validates a controller process exit and a planned daemon restart for a stopped orphan, not abrupt host power loss, arbitrary concurrent jobs, or active-container daemon crash semantics. If restart changes identity or leaves uncertainty, quarantine is the correct result. Run logs must confirm success.

## ADR-024 — Record actual validation without promoting the security label

**Status:** Synthetic Phase 2 implementation gates passed; hosted or untrusted execution remains unapproved.

**Context:** A real worker passed the complete opt-in suite, including its stopped-orphan service restart probe. Passing these bounded cases is useful evidence, but not an exhaustive isolation/security assessment.

**Decision:** Record immutable image IDs, run URLs, exact measured cgroup values, test counts, and recovery outcomes in the validation checkpoint; mark implemented synthetic gates complete in the roadmap. Retain the experimental report profile and explicit trust requirement. No public endpoint, automatic model execution or production deployment is added.

**Alternatives:** Promoting the label immediately would conflate a reproducible synthetic audit with independent containment assurance; leaving all implemented gates unchecked would conceal actual measured progress.

**Consequences:** Future releases need independent security review, approved and verifiable release provenance, appropriate resource/availability benchmarks, trusted artifact attestation and deployment-specific controls before arbitrary untrusted workloads or shared infrastructure. The observed restart is a planned service restart with a stopped orphan, not a power-loss or active-job crash certification.

**Validation:** GitHub run [51964172714](https://github.com/keshav-const/ProjectX/actions/runs/51964172714) succeeded, all 11 actual probes passed in 17.887 seconds and the final labeled inventory check passed. Local discovery: 56 passed, 11 explicitly skipped live cases; Node 16/16, typecheck, focused ESLint and production build passed. Previous unrelated full-lint debt remains documented.

## ADR-025 — Transactional single-host Phase 3 job state and queue

**Status:** Implemented locally; not a distributed deployment.

**Context:** Investigations outlive HTTP requests. Job progress, evidence verdict, owner, retries, cancellation and takeover after interruptions need durable, transactional state.

**Decision:** Introduce a separate Python service package with strict Pydantic job contracts and SQLite WAL. Atomically create owner-scoped idempotent jobs, claim with a transaction and random fencing token, store events in the same transaction, distinguish completion from verdict, bound active jobs and retries, and explicitly fail interrupted attempts rather than automatically replaying them. Clients may select only compiled-in trusted fixture IDs, not commands, URLs, witness text or paths. Worker lease and callable API follow separately.

**Alternatives:** PostgreSQL provides stronger concurrent/multi-host operation but no database is provisioned for this project; Redis/Celery add a second infrastructure component and delivery/reconciliation semantics; Temporal introduces robust workflow orchestration but a heavier operational dependency. A single transactional store is simpler to test now and avoids dual-write gaps. PostgreSQL and a scalable scheduling mechanism are future migration candidates, not silently claimed as implemented.

**Consequences:** Single host only; retention, quota-by-bytes, migrations beyond schema bootstrap, multi-host claiming and operational backup policies are deferred. SQLite files must be on a private local filesystem. No automatic arbitrary execution.

**Validation:** Store tests cover concurrent claim exclusivity, stale claim fencing, persistent reopen, owner scoping, idempotency conflict, queue capacity, cancellation, retries and interrupted recovery.

## ADR-026 — Internal FastAPI boundary and short-lived service identity

**Decision:** Add FastAPI with Pydantic versioned DTOs, explicit small request bodies, generic validation errors, owner derived exclusively from a short-lived HMAC-signed server assertion, not from client input. A separate secret is required; bind assertion audience and expiration, verify in constant time. Default service configuration lives in a private operator-owned directory. The API exposes submit/list/detail/events/cancel/retry only for trusted compiled-in fixtures.

**Why and alternatives:** FastAPI directly integrates the Python engine and schema validation; Flask requires more contract glue; Next.js-only routes would cross the execution boundary. Existing Auth.js sessions remain the browser identity source; forwarding GitHub OAuth tokens or trusting browser headers is inappropriate. A custom minimal HMAC assertion is intentionally only an internal bridge, not a public OAuth authorization server; production should use managed service identity/mTLS or audited JWT middleware. The assertion can be replayed during its short lifetime, so use private transport/TLS and never expose the secret to a browser.

**Validation:** API tests verify missing/expired/tampered identities, owner isolation, idempotency, rejected extra fields, unsupported fixtures and bounded body. No user-controlled executable payload accepted.

## ADR-027 — Independent fixture worker, fenced completion and content-addressed reports

**Decision:** Use a separate CLI worker process with a private exclusive POSIX lease. Reuse the existing investigation engine only with compiled-in synthetic source/witness code, never a network-supplied repository. On startup under the lease, mark interrupted running jobs failed/cancelled; never automatically replay. Pass cancellation into the engine. Persist bounded canonical JSON evidence atomically under its SHA-256 before publishing completion, and only return evidence via an owner-scoped job lookup with digest verification. A cancelled or failed attempt does not publish a verdict.

**Alternatives:** FastAPI BackgroundTasks are request-process-bound, losing work on restart; separate Celery broker adds delivery and state reconciliation; arbitrary witness APIs would bypass Phase 2's untrusted-execution gate. Content-addressed local disk avoids an external object store for single-host development; production needs authenticated artifact provenance, quotas and retention.

**Consequences:** Worker and web API share private local storage. Local execution is strictly selected synthetic fixtures, not general repository execution. Abrupt worker exit may leave a short-lived fixture subprocess and unpublished artifact; never claim power-loss/hostile workload recovery. No signed attestation. Error metadata is redacted to fixed codes.

**Validation:** Actual API -> durable job -> worker -> Python and TypeScript differential -> verified artifact tests; wrong owner and corrupt artifact refused; lease, interrupted job, failure and cancellation tested.

## ADR-028 — Signed GitHub App inbox, explicit installation ownership, no automatic execution

**Decision:** Accept only bounded raw webhook bodies with HMAC-SHA256 verification and approved operator mappings of installation ID + repository ID + canonical repository name to an internal owner. Persist minimal issue/PR metadata; deduplicate delivery IDs and exact body hashes transactionally. Same-repository PRs retain full base/head commit SHAs; fork PRs are refused in this first scope. Inbox reads are owner-scoped. Disabled unless a separate webhook secret is supplied. No execution is triggered.

**Why:** GitHub App webhooks are suitable for asynchronous developer workflows and fine-grained authorization; polling wastes requests and broad OAuth/PAT credentials should not be forwarded into an execution environment. Allowlisting installation/repository identity prevents a webhook from granting itself access. This is an intake boundary, not a complete installation lifecycle or public webhook deployment.

**Alternatives:** OAuth API polling, shared global PAT, automatic execution on PR events. The latter is prohibited until security acceptance. Future ownership synchronization/revocation and delivery retention require dedicated work.

**Validation:** Synthetic signed and tampered delivery tests, replay across delivery IDs, unauthorized installation and fork rejection, owner-isolated inbox and no executable job created. Official protocol: https://docs.github.com/en/webhooks/using-webhooks/validating-webhook-deliveries.

## ADR-029 — Read-only GitHub App acquisition by pinned commit and Git blob identity

**Decision:** Use operator-held GitHub App credentials to mint RS256 app assertions and repository-scoped contents-read installation tokens. Fetch repository metadata, exact full commit SHA, recursive tree and bounded source blobs through the fixed GitHub API origin without redirects. Check repository ID, commit/tree identities, truncation and blob size/hash (Git object SHA-1). Select bounded UTF-8 Python/TypeScript files, never clone or execute source; record skipped supported files. Keep private key and token out of job data and logs.

**Alternatives:** Cloning via Git can support full history but adds checkout/filter/configuration and credential lifecycle complexity; tarball downloads require safe archive and redirect handling; broad PAT risks excessive permissions. Separate static read-only source acquisition from execution and keep operator approval explicit.

**Consequences:** A selective index is not full repository coverage; maximum 80 files, 96 KiB each, 768 KiB total, 10,000 tree entries. Forks, unsupported files and truncated trees are not accepted as complete inputs. GitHub App credentials and actual installation have not been configured. This adapter is exercised against mock HTTP responses, not claimed as live GitHub authentication. Production needs acquisition quotas, timeout/retention and revocation review.

**Validation:** Mock transport checks requested repository scope, read-only permissions, pinned URLs, exact blob hashes, rejected mutable refs, truncated trees and corrupt bytes. Protocol reference: https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app.

## ADR-030 — Native syntax adapters and bounded targeted retrieval

**Decision:** Parse Python with stdlib ast and TypeScript/TSX with the already installed TypeScript Compiler API in a bounded separate Node subprocess. Treat source as text, never import it or run package scripts. Collect function/class/type symbols, line ranges, import specifiers, syntactic calls and best-effort local import edges. Use deterministic lexical scoring over symbols, paths and calls, return at most eight bounded code excerpts with commit/blob citations and test labels. Track parser errors, index truncation and skipped files.

**Alternatives:** Generic line chunking lacks program structure; Tree-sitter is promising across more languages but introduces bindings and grammars; full TypeScript Program/type checker or LSP requires resolution and project configuration; semantic embeddings introduce model cost and evaluation before we have a retrieval baseline. Native parsers are a narrow, dependency-light baseline for the two supported languages. The TypeScript compiler parses but does not execute repository code.

**Consequences:** This is syntax-level repository intelligence, not semantic call resolution or comprehensive graph analysis. Dynamic imports, aliases, nested scopes, unsupported syntax and capped files may be incomplete. Static parser attack surface requires review before accepting untrusted public ingestion. No model calls or vector index yet.

**Validation:** Real native Python AST and TypeScript Compiler API parse tests verify symbols, syntactic calls, local import edges, test context and error reporting; source snippets are bounded.

## ADR-031 — Operator-indexed PR revisions and replayable event stream

**Decision:** Add a separate static indexing CLI that rechecks the current installation grant, acquires only the recorded base/head SHA, builds the index and persists its content-addressed artifact before exposing context via an owner-scoped API. Revoked or changed grants block context retrieval. Job progress uses short-lived server-sent events with persisted sequence cursors, terminal events and reconnect support; normal event history remains accessible.

**Alternatives:** Automatic webhook-driven source processing would require stronger quotas, queue integration and credential lifecycle; storing arbitrary source directly in the product database complicates retention. WebSockets are unnecessary for one-way progress, while polling alone is simpler but loses immediate updates.

**Consequences:** Static indexing is explicit operator work; private source is stored locally and requires deployment-specific privacy/retention policy. No code execution. SSE streams close after roughly 15 seconds and clients reconnect with the last event ID. Full distributed tracing and production event delivery remain separate.

**Validation:** API integration verifies exact revision mapping, wrong-owner/revoked access refusal, content-addressed retrieval and SSE terminal/cursor replay. No real App credentials are configured.

## ADR-032 — Next.js authenticated server-side service bridge

**Decision:** Keep Auth.js browser authentication, expose a narrow fixed-operation Next.js BFF route and mint a fresh short-lived service assertion using only the authenticated user ID. Validate loopback HTTP or HTTPS destination, reject arbitrary forwarding, require same-origin mutations and bounded JSON submission, forward only idempotency and event cursor headers, disable caching and redirects. Do not pass browser OAuth credentials or the service signing secret.

**Alternatives:** Direct browser-to-FastAPI calls require standalone browser auth/CORS and expose service topology; passing the user's GitHub OAuth token violates separation; generic reverse proxy makes arbitrary upstream endpoints reachable. The narrow server bridge preserves the existing login and service isolation.

**Consequences:** Internal service URL and shared secret are server-only deployment configuration. The old V1 Auth.js OAuth-token exposure is separate technical debt. Production needs TLS/private routing, deployment-specific origin config and service identity review.

**Validation:** TypeScript tests verify actual interoperability with Python token verification and exact route/origin allowlists; production build and authenticated live deployment checks remain separate.

## ADR-033 — Integrated live job dashboard and static context browser

**Decision:** Extend the existing Investigations page without removing local JSON import. Submit only selectable synthetic fixtures, display real persisted status and attempts, subscribe to replayable SSE and support cancellation/retry. Open stored evidence only after checking delivered bytes against the job's SHA-256 and existing report parser. Expose inbox and bounded static context search with source/blob citations and coverage limitations.

**Alternatives:** A separate frontend would fragment the existing product; browser-only simulated jobs or optimistic verified status would be misleading; full workflow graph and arbitrary witness fields are premature. Keep the UI narrow and use actual backend records.

**Consequences:** UI requires existing Auth.js credentials plus internal service setup; if absent, local evidence import still works. No user source execution or live GitHub installation is enabled by the UI. Browser-authenticated manual QA remains necessary before deployment.

**Validation:** Typecheck and focused lint on the bridge/dashboard, Node report/bridge tests, Python service end-to-end worker tests and production build.

## ADR-034 — Opt-in isolated service worker and bounded diagnostics

**Decision:** Keep compiled-in fixtures as the only executable job inputs. A dedicated operator may configure an immutable sandbox image ID for the service worker, using the same Phase 2 worker-state directory as all controllers for the daemon. Preflight and journal checks occur before claims; isolation or cleanup failure stops scheduling without fallback. Extend the disposable live workflow with actual queued isolated Python and TypeScript fixture results. Log request IDs, method, route template, status and elapsed time; omit bodies, query terms and credentials. Move synchronous store writes off the FastAPI event loop.

**Alternatives:** Always local execution would not exercise the integration with Phase 2; always requiring Docker would prevent offline development and would not itself certify security. Fully distributed OpenTelemetry, metrics collection and production worker deployment require operational choices of their own.

**Consequences:** Default worker runs trusted synthetic fixtures locally; configured candidate runs these only in gVisor. No arbitrary code or public execution. Request logs are metadata-only and SSE timing measures stream creation rather than full duration. Separate storage, worker health monitoring, retention and production readiness remain open.

**Validation:** Local tests assert isolation failure before claim and no fallback after a boundary error. Opt-in real test validates both queue-to-gVisor report pipelines on the disposable CI worker; actual CI result must be inspected before claiming live success.

## ADR-035 — Final consistency checks for evidence, citations and isolation refusal

**Decision:** Enforce the completed-report SHA-256 shape in durable storage (not just in the artifact reader), bound citation end lines to actual returned excerpt lines, and convert a configured isolated engine's validation errors into worker-stopping boundary errors. Exercise real RS256 signing and verification with an ephemeral synthetic key.

**Why:** Invalid artifact IDs must never become completed jobs, excerpts must not cite unavailable lines, and a changed sandbox daemon configuration must not become an ordinary retryable workload failure. The GitHub signing mechanism can be checked locally without real App credentials.

**Alternatives:** Relying on UI validation or mock signer behavior alone misses these invariants. The new test key exists only in memory; no real GitHub App keys are generated or published.

**Validation:** Focused regression tests verify malformed digest refusal, citation line ranges, no fallback on policy refusal and actual RSA signature verification.

## ADR-036 — Phase 3 prototype acceptance, operational gates remain separate

**Decision:** Close the controlled single-host prototype implementation checkpoint on the feature branch. Record exact tests, real isolated synthetic results, commands, limitations and the remaining gates in [Phase 3 validation](docs/phase3-validation.md). Keep the live GitHub App, authenticated browser, deployment, multi-host operation and untrusted-execution gates open.

**Why:** The actual Phase 3 service pipeline now runs both approved fixtures locally and through the dedicated runsc candidate. A proven synthetic pipeline and mocked GitHub transport are materially valuable but are not evidence of a live installation, a production service or independently accepted isolation.

**Alternatives:** Marking every original milestone requirement complete would conflate implementation with operational verification; prematurely switching to distributed infrastructure or arbitrary code would introduce problems before the underlying boundaries have been tested. Retain the smallest demonstrable prototype and advance the remaining gates explicitly.

**Consequences:** No merge, deployment, secrets provisioning, arbitrary execution or AI-generated witness capability is implied. Continue the existing branch with a live integration checkpoint before expanding scope.

**Validation:** Local regression tests and build, actual two-process HTTP smoke, dedicated real sandbox workflow and isolated queue integration. See the validation checkpoint for exact observed results and outstanding manual checks.

## ADR-037 — Keep OAuth credentials out of browser sessions

**Decision:** Remove the GitHub provider access token from the Auth.js session callback. Existing authenticated V1 GitHub routes recover it server-side from the encrypted Auth.js cookie, using the configured secret/cookie convention, and require its stored application user ID to match the authenticated session. They fail closed when the token is absent, rather than silently using a global PAT for a user authorization decision. Browser-visible profile fields and the existing GitHub login remain unchanged.

**Why:** Auth.js's session endpoint serializes the session callback result to the browser; an encrypted cookie does not protect a credential copied into that JSON. A shared PAT can also produce authorization results for the wrong identity. This is a prerequisite for hosting the V2 authenticated workflow.

**Alternatives:** A server-side encrypted credential vault or database-backed sessions would improve credential revocation/rotation but require migration and key-management design. Forwarding the provider token to the internal investigation service is unnecessary and prohibited. The existing cookie is a pragmatic narrow change; Auth.js's pinned JWT decoding API is version-sensitive and must be regression-tested before upgrades.

**Validation:** Test real Auth.js JWE decoding for HTTP and HTTPS cookies, chunked cookies, wrong owner, malformed cookie and rejected bearer-only credentials. Run TypeScript typecheck and focused lint; production-browser session verification follows in the integration checkpoint.

## ADR-038 — Explicit public webhook ingress, private job API

**Decision:** Add one Next.js POST route at `/api/github/webhook`. Enforce a 256 KiB streamed raw-byte limit, JSON media type, bounded delivery/event headers, and constant-time HMAC-SHA256 verification using a separate webhook secret before sending the exact bytes to the fixed private FastAPI webhook route. Forward no cookies, OAuth credentials, browser session assertions or arbitrary destination. FastAPI independently verifies the same signature and operator grant. Return only generic delivery acknowledgement/refusal.

**Why:** GitHub needs a public HTTPS destination while the job API must stay private. Re-serializing JSON would break signature verification; a generic proxy would expose unrelated endpoints. Early HMAC validation keeps unauthorized payloads away from the internal inbox. The ingress does not authorize a repository or schedule work.

**Alternatives:** A dedicated reverse proxy with a path allowlist is a valid deployment alternative; exposing the entire FastAPI app or accepting a third-party relay without verifying raw signatures is not. An API gateway/rate limiter is still required for a public production host.

**Validation:** Focused tests assert byte-exact forwarding, no browser headers, tamper/oversize/media-type/destination refusal and generic upstream errors. A real GitHub-to-HTTPS delivery requires owner-controlled hosting, DNS/TLS and App registration.

## ADR-039 — Durable, monotonic installation revocation

**Decision:** Persist negative authorization tombstones for signed `installation.deleted`, `installation.suspend`, and `installation_repositories.removed` events affecting configured grants. A wildcard installation tombstone blocks all its approved repositories; a repository tombstone blocks only that repository. Reject new deliveries and static acquisition/publication under revoked grants; omit old inbox metadata and refuse context retrieval, including after restart. Also check current configured owner/name on inbox reads. Ignore added/unsuspend for granting access.

**Why:** Removing a GitHub App installation or repository must cut access to previously acquired private material, not merely stop fresh acquisition. Webhook replay and asynchronous delivery ordering must not silently reactivate an old grant. An approved operator mapping remains necessary but is no longer sufficient after revocation.

**Alternatives:** Poll GitHub for live installation status on every read (additional credentials, requests and availability coupling), or automatically restore on added/unsuspend (unsafe with delayed deliveries). Tombstones conservatively deny even after unsuspension; operator-reviewed reinstallation with a fresh installation identity or an explicit future regrant procedure is required. Missed deliveries, instantaneous in-flight request revocation, physical deletion/backup retention and ongoing reconciliation remain operational concerns.

**Validation:** Signed/invalid/replayed revocation tests, ignored restoration, revoked inbox/context, persisted restart refusal and blocked index publication. No webhook creates an execution job.

## ADR-040 — Confirm installation token scope and revoke immediately

**Decision:** After requesting a repository-ID-restricted contents-read installation token, verify returned permissions and independently query the token's installation repository list. Require exactly one matching repository ID/name before fetching Git objects. Explicitly revoke the minted token via GitHub in a finally block on success or failure; treat failed revocation as a failed acquisition. Read App PEM only from an owner-controlled, private, regular no-symlink file.

**Why:** Requesting minimal scope is not equivalent to confirming it. The acquisition process has no reason to retain even a short-lived credential after fetching a snapshot. GitHub documentation describes the repository restrictions, token expiration and revocation endpoint. A failed cleanup must be visible to operators without printing credentials.

**Alternatives:** Reuse one token across many acquisitions (fewer API calls, larger credential lifetime/scope), or cache an App token (unnecessary for this bounded operator path). The extra network call and strict single-repository checks deliberately fail closed; organization-wide/enterprise installations are not supported. If revocation fails, GitHub's token expiry is the final fallback; investigate before retrying.

**Validation:** Mock HTTP tests verify scope/count, extra permission refusal, revocation after successful/failed acquisition, failure on unsuccessful revocation and private-key file permissions. The separate live verification will exercise actual GitHub with the owner's provisioned App.

## ADR-041 — Authenticated production-build integration harness

**Decision:** Add a disposable integration harness that starts independent real Next.js, FastAPI and worker processes on loopback with fresh secrets and a private temporary SQLite/artifact directory. Seed two standard Auth.js encrypted JWE session cookies for synthetic identities with resolved user IDs, using the library's actual encoder. Do not add a test login or an auth bypass to the application. Test the actual browser/API/session path and independent worker, not a mocked fetch response. CI installs a pinned Playwright version and Chromium only for testing.

**Why:** Authenticated route and UI behavior cannot be established by anonymous smoke tests or mocks alone. A seeded genuine session tests cryptographic cookie verification, session callback serialization, user isolation, BFF mutation/identity handling, actual execution/evidence and browser behavior without requiring live OAuth secrets or a MongoDB account. It intentionally does not exercise GitHub OAuth consent/callback or initial DB user creation.

**Alternatives:** Always test real interactive OAuth in CI (requires fragile external authorization and sensitive credentials), or add a test-only provider (risks an accidental production bypass and changes auth behavior). Test sessions are created only out of process with a random secret; all test services and data are temporary and never public. The user-driven live OAuth checkpoint remains mandatory.

**Validation:** Production Next build plus the authenticated HTTP run passed locally: token redaction, no/expired/tampered/bearer-only session refusal, origin/strict input gates, owner isolation, cancel/recover/retry, both fixture runtimes, digest verification, SSE replay, raw signed ingress/deduplication, static index context and revocation. Local Chromium binary is missing; the separately triggered GitHub Actions browser run must be inspected before claiming success.

## ADR-042 — Owner-provisioned live GitHub App acceptance gate

**Decision:** Provide an explicit live verification CLI and owner-enabled, environment-protected feature-branch CI job. Use the real GitHub App JWT to check the current App and approved installation metadata, require selected repositories and the four minimal read permissions, obtain and verify a narrowly scoped installation token, fetch exact commit/tree/blob data, revoke the credential and statically index searchable symbols. Optionally check a real App webhook delivery ID and configured HTTPS ingress using GitHub's delivery API; require the correct installation/repository and ProjectX's actual 202 acknowledgement. Output only counts, commit and boolean gate results.

**Why:** The ChatGPT repository connector is not ProjectX's own GitHub App and cannot supply or manage its private credentials. A mock, PAT, or public anonymous Git read cannot prove App authentication. User-controlled keys and an optional dedicated Actions environment enable a repeatable real test without publishing secrets or using the application worker.

**Alternatives:** Manually curl the GitHub API (not an end-to-end check of our acquisition code), embed App secrets in the repo or pass them through chat (unacceptable), expose the internal API (unacceptable). The live job is disabled unless the owner explicitly enables the repository variable and configures the environment. No automatic registration, billing, deployment or public ingress provisioned. Real incoming event persistence and real OAuth/browser callbacks must additionally be observed against the configured host.

**Validation:** Unit gates check read-only selected-repository installation and correct delivery metadata. Live results cannot be claimed until the owner provisions the credentials and endpoint and the real job succeeds. GitHub official references: https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/registering-a-github-app and https://docs.github.com/en/rest/apps/webhooks.

## ADR-043 — Offline source retention with reference-safe artifact sweep

**Decision:** Add a dry-run-first operator retention command for the single-host prototype. Select old GitHub inbox/index rows (default 30 days) and any revoked rows. Under a DB transaction remove index references before inbox metadata, preserving all job records and authorization revocation tombstones. Remove only unreferenced content-addressed artifacts related to removed indexes or old orphan artifacts; protect digests referenced by any retained job/index. Apply requires explicit confirmation that API, worker and indexer are stopped.

**Why:** Blocking access is not physical removal. Private source and reports can otherwise remain indefinitely. Deleting an artifact by age alone may destroy evidence still referenced by a job or another revision. Commit metadata removal first so a crash leaves an orphan instead of a dangling live reference. The current storage has no distributed lifecycle locks, so this is deliberately offline maintenance.

**Alternatives:** Automatic TTL deletion in a running API would race with artifact publication; object storage lifecycle policies cannot understand DB references without reconciliation. A production design needs coordinated online garbage collection, legal retention/privacy requirements, backup policy and audited deletion. This version does not erase backups, securely wipe storage, remove job history or guarantee deletion of immediately orphaned recent artifacts after a crash. Old non-revoked deliveries can reappear if GitHub redelivers after their dedup metadata expires; tombstones are never expired.

**Validation:** Temporary fixture storage tests verify dry-run, apply confirmation, old/revoked metadata removal, shared digest preservation, live-index/job preservation, orphan age and persistent revocation. No actual user data was deleted.

## ADR-044 — Clear stale context at authorization refresh and session changes

**Decision:** Clear the rendered repository excerpt and selected delivery when refreshing the owner inbox; invalidate earlier asynchronous search responses when a new search/selection/refresh occurs. Scope the investigation panel to the currently authenticated application user ID, remounting it on identity change. Hide a service-stored report whenever the current authenticated owner no longer matches; keep explicitly imported local reports independent.

**Why:** The backend correctly refuses a revoked grant, but a previously rendered private source excerpt could remain visible in the old UI after refreshing. A stale network response or identity change must not repopulate another user's display. The browser cannot retrospectively erase information already viewed; this is a display-state safeguard, not stronger server authorization.

**Alternatives:** Force a full page reload on every refresh or session change (simpler but loses local user work), or maintain a complex cache keyed by session identity (unnecessary for a narrow dashboard). Invalidation and ownership-scoped rendering avoid stale display without introducing another client data store.

**Validation:** Focused frontend typecheck/lint and authenticated Chromium gate refresh the inbox after signed suspension and assert the old excerpt is no longer visible. The API continues to reject revoked and wrong-owner access, independently of the UI.

## ADR-045 — Separate live static acquisition from live delivery acceptance

**Decision:** A real App installation with the strict read-only permission/identity checks may pass the static acquisition gate while its webhook is inactive. Require issue/PR event subscriptions only when the operator requests verification of an actual GitHub-generated delivery. The result always identifies whether delivery verification occurred.

**Why:** Source access and webhook delivery are independent protocols. Requiring a public URL and active subscription just to test authenticated read-only Git acquisition forces premature hosting; pretending a source-only success verifies real webhook delivery is equally incorrect.

**Alternatives:** Require the whole external deployment before any App validation, or use a mock event as live evidence. Neither gives an incremental, honest acceptance path. Source authorization remains mandatory in both modes.

**Validation:** Unit verification permits inactive-event App registration for source-only checks, and refuses it when actual delivery acceptance is requested.

## ADR-046 — Explicit accessible fixture control name

**Decision:** Use a stable explicit accessible name for the fixture selector and locate it by the actual combobox role in the browser test.

**Why:** Real Chromium run 52590184022 authenticated and passed the HTTP cancellation/recovery checks, but timed out trying to locate the implicitly labelled fixture control; a nested label can incorporate the option text in its computed accessible name. A semantic control name is better for assistive technology and reliable end-to-end testing than using a CSS class or positional selector.

**Alternatives:** A generic CSS locator could bypass the naming issue but would conceal an accessibility ambiguity. Explicitly label the existing select instead, without changing the UI styling or test assertions.

**Validation:** Typecheck, focused frontend lint and syntax-check the harness. The full Chromium flow must rerun successfully before accepting the browser gate.

## ADR-047 — Record observed authenticated browser acceptance; hold external gates open

**Decision:** Record the passed production-build HTTP and Chromium acceptance on the feature branch, including the earlier selector failure and actual successful rerun. Mark credential redaction, public signed ingress, monotonic revocation, private App token scope verification, offline retention, and the seeded-session browser flow implemented and tested. Keep live project-owned App registration, actual GitHub API acquisition, GitHub-generated HTTPS delivery and interactive OAuth/MongoDB callback acceptance blocked on owner-controlled credentials and hosting. Keep production infrastructure and independent isolation approval separate.

**Why:** The browser test ran real processes and seeded standard encrypted Auth.js cookies rather than bypassing auth, but it cannot demonstrate the actual OAuth exchange or external App authorization. GitHub developer settings required separate sign-in; the repository connection cannot supply ProjectX's own App key. Describing synthetic webhook/credential tests as a live GitHub integration would be inaccurate.

**Alternatives:** Wait until all real external credentials are available before testing any application functionality, or mark the external integration successful from mocks; both obscure useful evidence and outstanding work. Publish the verified narrow slice and an exact owner-controlled setup procedure, without merging or enabling autonomous execution.

**Validation:** [Chromium workflow 52590883451](https://github.com/keshav-const/ProjectX/actions/runs/52590883451) passed both fixture submissions and evidence display, cross-owner boundaries, static context, revocation refresh and authenticated HTTP checks. Dedicated [runsc workflow 52590184014](https://github.com/keshav-const/ProjectX/actions/runs/52590184014) passed all 11 probes and both isolated queued runtime fixtures. [Live App workflow 52590183856](https://github.com/keshav-const/ProjectX/actions/runs/52590183856) was skipped; no external integration claim. [Setup](docs/phase3-live-setup.md) and [validation](docs/phase3-validation.md) capture remaining gates.

## ADR-048 — Safe live acceptance stage diagnostics

**Decision:** Report fixed, non-sensitive milestones in the operator-owned live GitHub App check (key/configuration, app/installation, scoped acquisition with token revocation, static index/search, optional hosted delivery). On failure report only the fixed stage and optional numeric GitHub HTTP status. Validate that the PEM can actually sign a JWT before requesting GitHub. Never print exception text from external responses, headers, key material, repository source or request URLs.

**Why:** After the owner provisions credentials, a generic failure message does not distinguish a missing/invalid key from a GitHub registration denial, repository scope rejection, or parser failure. Clear stage boundaries make the first real acceptance run actionable without compromising credentials.

**Alternatives:** Verbose HTTP/debug logging or full stack traces can expose secrets or private source. Hiding the stage entirely slows diagnosis. This structured, fail-closed status is a narrow compromise; checks and permissions are unchanged.

**Validation:** Focused tests verify sanitized diagnostics (including numeric HTTP denial), no progress reported for failed stages, and the existing registration/acquisition tests. Live acceptance must still be observed on the owner-enabled workflow.

## ADR-049 — Preserve latest-wins CI and explicit external acceptance gates

**Decision:** Keep the existing `cancel-in-progress: true` concurrency policy for dedicated runsc and Chromium checks. Treat cancellation, skipped opt-in jobs, actual test failure and success as different outcomes. Record exact final-code runs in the [validation checkpoint](docs/phase3-validation.md); do not weaken the credential gate to force a green check.

**Why:** Small, frequent commits are intentional. Rebuilding the browser and sandbox image for every superseded commit consumes runner resources and delays useful feedback. Five historical cancellations, two opt-in skips and the already-fixed fixture selector failure explain the reported red checks. The new run's live App job also skipped before accessing credentials, so it is not a private-key failure nor proof of live integration.

**Alternatives:** Queue every historical run (longer feedback and repeated cost), disable CI (no evidence), remove opt-in (unsafe access to credentials), or rerun obsolete commits to alter appearance (misleading). None improve the acceptance of the current code. Keep fast local regression checks and let the latest matching code run to completion; consult the individual workflow conclusions rather than the aggregate icon.

**Validation:** [Runsc 52735900717](https://github.com/keshav-const/ProjectX/actions/runs/52735900717) and [Chromium 52735900667](https://github.com/keshav-const/ProjectX/actions/runs/52735900667) both passed on `e2b5979`. Local Python discovery: 86 passed, 12 dedicated live tests skipped; Node 22 passed and typecheck passed. [Live App 52735900706](https://github.com/keshav-const/ProjectX/actions/runs/52735900706) skipped; confirm the explicit repository variable before trying again. Hosted webhook and OAuth remain external acceptance gates. No merge, deployment or Phase 4 execution.

## ADR-050 — Fail fast on incomplete owner-owned App inputs

**Decision:** Keep the repository-level opt-in, branch check, environment restriction and final-step-only secret injection. Validate the two numeric App/installation IDs before dependency installation, and label a missing PEM by its expected secret name at the final verification step. No configured value is printed.

**Why:** The owner enabled the repository variable and the rerun of workflow 52735900706 reached the runner successfully. Dependency installation passed, but the final step reported missing configuration. The owner's settings screenshot showed the installation ID and opt-in; the App ID was not listed. Checking non-secret IDs early avoids wasting runner time, and distinct missing-input errors remove ambiguity without disclosing credentials.

**Alternatives:** Keep the generic failure (hard to diagnose), expose environment values (unnecessary and potentially unsafe), or remove the opt-in (violates explicit owner approval). The new preflight preserves the existing security boundary. GitHub's string comparisons are case-insensitive; uppercase TRUE satisfied the existing opt-in, so no gate rewrite is necessary.

**Validation:** Rerun attempt 2, job 163240812636, failed before actual GitHub authentication. Local Bash syntax checks and two Node regression tests cover missing/invalid IDs, successful numeric IDs, and absent PEM without loading any real credentials. The next eligible run validates the owner's configuration; actual acquisition remains unverified until it passes.

## ADR-051 — Treat installation credentials as opaque bearer tokens

**Context:** The owner moved the App ID into the environment's variable context. [Live run 52743557357, attempt 2](https://github.com/keshav-const/ProjectX/actions/runs/52743557357/attempts/2) passed both ID checks, RSA key signing, real GitHub App registration and selected read-only installation verification, then failed in scoped pinned acquisition. No credential or response body was logged. The previous adapter allowed only letters, digits, underscores and hyphens. [GitHub's October 2, 2026 rollout notice](https://blog.github.com/changelog/2026-10-02-stateless-github-app-installation-tokens-rolled-out/) confirms that installation credentials now use a longer stateless JWT-shaped format and should be handled opaquely.

**Decision:** Accept bounded opaque RFC-style bearer strings including periods rather than infer token identity or authorization from a legacy character pattern. Keep a generous 8 KiB transport cap to reject oversized values; reject whitespace, controls, non-ASCII or other non-bearer characters. Do not decode JWT claims, inspect a token prefix for authority, print credentials or request a legacy format. Continue checking actual minted permissions, the independent installation repository listing, repository and pinned Git object identities, blob hashes, budgets and revocation in the same way. Report only fixed policy codes (never paths, content, headers or response bodies) for explicit acquisition failures.

**Alternatives:** Pin a deprecated compatibility header (no longer supported after November 2026); decode and trust token claims (not a substitute for API scope verification); accept arbitrary header bytes (injection risk); ask the owner to regenerate a functioning PEM (does not address token handling). The selected behavior is backward compatible with old tokens and bounded for future provider changes.

**Validation:** Ten focused GitHub source/live-gate unit tests passed, including a synthetic stateless token with periods, repository scope enforcement and token revocation, malformed/oversized token rejection before transmission, and fixed policy-only diagnostics. The original live run did not confirm acquisition or revocation; the next actual run must prove both. Webhook delivery and interactive OAuth remain separate acceptance gates.

## ADR-052 — Accept verified live static source acquisition separately from hosted integration

**Decision:** Mark real GitHub App source acquisition accepted after the observed successful workflow on the exact published commit. Keep actual webhook and interactive OAuth as separate open gates. This validates a bounded read-only source acquisition, not arbitrary repository execution or a hosted service.

**Why:** The owner correctly configured the IDs and key. The live API confirmed the App and installation, scoped the credential narrowly, verified immutable Git objects, revoked the token and indexed the selected files. Unlike prior mock tests, this is independent external evidence. The stateless token compatibility fix passes with existing controls intact.

**Alternatives:** Mark the whole phase complete from a source-only pass (would overstate actual hosted integration); continue treating successful static acquisition as unverified (would discard useful evidence). Track each measurable gate separately.

**Validation:** [Run 52744626190](https://github.com/keshav-const/ProjectX/actions/runs/52744626190) passed at `a80a84bd772a672fc21a8d06ed785b0fe6203f72` with 80 selected files, 40 skipped supported files, 360 indexed symbols, successful context search, verified installation scope and token revocation. The optional webhook result is explicitly false; real interactive login and database persistence were not tested by this check. [Runsc 52744626150](https://github.com/keshav-const/ProjectX/actions/runs/52744626150) passed on the same code. [Authenticated Chromium 52744626139](https://github.com/keshav-const/ProjectX/actions/runs/52744626139) also passed with synthetic authenticated sessions. See the [acceptance checkpoint](docs/phase3-validation.md).

## ADR-053 — Expose only a development webhook relay, never the app or worker

**Decision:** For owner-operated local acceptance, keep Next.js and FastAPI on loopback. Add a minimal Node HTTP listener on loopback port 8787 that forwards only the exact `POST /api/github/webhook` to the fixed local Next.js webhook route. A temporary HTTPS tunnel can point at that listener. Reject other methods/paths/query strings, invalid required headers and bodies over 256 KiB; bound concurrent bodies, header/receive/forward times; transfer exact bytes and only four delivery headers. The existing BFF and FastAPI still verify HMAC independently. The relay returns ProjectX's generic acknowledgement only if it actually receives that acknowledgement from the BFF. It never holds secrets, handles OAuth, forwards cookies or accepts execution requests.

**Why:** GitHub needs an Internet-reachable HTTPS receiver, but local interactive OAuth works on loopback and our queue/worker is not approved for public execution. A tunnel to the entire web app or API would unnecessarily broaden the attack surface. A short-lived development receiver lets the owner prove real signed delivery without provisioning a public app, changing DBs or opening an internal service.

**Alternatives:** Direct tunnel to Next.js (also exposes auth/review/job routes), direct tunnel to FastAPI (exposes internal boundary), full managed deployment (requires TLS/network/IAM and operational approval), or polling GitHub instead of webhooks (not the same delivery integration). The relay is a small route allowlist with bounded traffic, not a production gateway or DDoS solution. A stable hosted environment can later use its own path-restricted ingress and rate limits.

**Validation:** Three real local HTTP regression tests verify path/method rejection, missing signature/header refusal, exact non-ASCII raw bytes, narrow headers and actual acknowledgement, and both Content-Length and chunked oversized-body refusal. No real GitHub delivery is claimed until the owner establishes HTTPS and validates the authenticated inbox.

## ADR-054 — Bind the OAuth session to a persisted immutable GitHub identity

**Decision:** For fresh OAuth sign-in require matching positive safe-integer GitHub provider account and profile IDs. Re-resolve the internal MongoDB ObjectId for each fresh login by atomic upsert on the unique `githubId` index. Wait for model initialization, retry a duplicate-key race as a non-upsert update, and fail the callback with fixed diagnostics if persistence fails instead of issuing a partially linked session. Preserve server-only provider credential handling. In explicit `PROJECTX_HOSTED_ACCEPTANCE=1` mode both sign-in and subsequent session-token refresh require the configured immutable owner GitHub ID; absent or invalid allowlist fails closed. Ordinary existing review mode remains separate.

**Why:** A real hosted acceptance is user-specific and must not grant arbitrary visitors an application session or assign repository ownership by display name, email or webhook actor. A freshly accepted OAuth login should demonstrate a stable, persisted DB identity, not a cookie with no resolved application owner. A unique index plus atomic update keeps concurrent first sign-ins tied to one identity.

**Alternatives:** Use GitHub login/name as identity (mutable), trust a supplied application ObjectId (authorization bypass), expose a synthetic login endpoint (not real OAuth), or issue partial sessions and silently retry (ambiguous acceptance). Keep Auth.js and the existing Mongoose schema to avoid a database migration during the live acceptance.

**Validation:** TypeScript typecheck and focused identity tests passed for account/profile mismatch, invalid IDs, ordinary mode, owner-only mode and missing/mismatched owner configuration. The existing encrypted-session regression must still pass in CI. Real provider consent and MongoDB upsert are owner-provisioned acceptance checks, not established by these unit tests.

## ADR-055 — Hosted acceptance permits identity and signed intake, not execution

**Decision:** In explicit hosted acceptance mode, request only GitHub identity/email OAuth scopes and reject repository scopes. Keep the original reviewer intact outside this mode. Refuse hosted model review and all investigation job mutations in the authenticated BFF; independently refuse API job mutation in intake-only mode. Do not start a worker in the hosted acceptance deployment. Add an owner-only, no-cache identity proof route that verifies the MongoDB document by the authenticated session's ObjectId and GitHub ID, exactly one provider identity, and the unique index. The response discloses only verification booleans and the caller's own internal ID used for the manual repository grant.

**Why:** The owner prefers hosted testing due to limited local RAM. A public HTTPS callback and signed GitHub webhook are needed, not publicly executable workload infrastructure or repository write permission. The previously validated trusted-fixture worker remains a separate dedicated CI/local capability. Real OAuth requires proof of DB persistence and same internal identity on subsequent logins, not just a successful redirect.

**Alternatives:** Expose a full worker or allow arbitrary OAuth users (unapproved hosted execution and unnecessary access); accept synthetic sessions as live OAuth proof (incorrect); trust a browser-supplied identity or create grants automatically (authorization risk); use a second secret/external admin endpoint (unneeded). Owner-controlled configuration and a narrowly authenticated read-only proof route establish the required evidence while preserving review mode outside acceptance.

**Validation:** Focused API tests confirm intake-only mode rejects submit/cancel/retry, still permits authenticated read operations, and rejects missing authentication. Identity tests verify the owner and minimal-scope policy. Production-build HTTP/Chromium tests include a second hosted-mode instance with synthetic sessions to check wrong-owner refusal, execution and model-review refusal, and that synthetic identity is not accepted as MongoDB proof. Actual GitHub OAuth and MongoDB proof remain pending owner configuration.

## ADR-056 — Host the acceptance stack as one non-executing Docker service

**Decision:** Provide `Dockerfile.acceptance` plus a hosted supervisor that starts only Next.js standalone and private loopback FastAPI. The platform handles HTTPS to Next.js; the API is bound to 127.0.0.1 and receives only service-authenticated read requests and signed intake. The supervisor enforces owner-only hosted mode and API intake-only mode, requires HTTPS origin, a dedicated Atlas development database and distinct secrets, permits at most the known owner-reviewed repository grant, and constructs least-privilege child environments. The App PEM and model key are not required. Docker excludes local credentials and state from build context; an entrypoint prepares the private state subdirectory and runs both processes as a non-root user. No Docker socket or worker is mounted or started.

**Why:** The owner reports insufficient RAM on their Mac and lost V1 credentials. Vercel/Netlify can serve the Next.js tier but their function lifetime and ephemeral filesystems cannot preserve the existing SQLite queue/inbox/artifacts and continuous worker on their own. A single hosted container preserves loopback isolation without adding a cross-provider public API, and the acceptance profile needs no execution. A mounted volume at `/var/lib/projectx` provides durable inbox state; an explicitly ephemeral instance is only for short-lived acceptance, not persistence across redeploys.

**Alternatives:** Separate Vercel frontend plus exposed FastAPI (additional network and authentication risk unless private connectivity exists); both tiers on a serverless function platform (no continuous worker or durable SQLite state); deploy an arbitrary execution worker (not approved); immediately migrate all data to a managed distributed database (larger change before proving OAuth). Make container portable and owner-configured; do not create paid resources automatically.

**Validation:** Three configuration tests confirm forced read-only settings, separate secret environments, specific database and TLS checks, and the installation/repository grant allowlist. Shell syntax and TypeScript checks passed. A credential-free GitHub Actions image test builds the actual image, exercises the signed synthetic webhook, rejects unauthenticated access, checks one persisted inbox item and zero jobs, and tests the private API bind. Docker was not available locally; the actual image workflow is the external validation gate, not real OAuth or GitHub delivery.

## ADR-057 — Retain MongoDB during live acceptance; target PostgreSQL for the production investigation core

**Decision:** Keep existing Mongoose identities/reviewer documents and the single-host SQLite intake/queue for current validation. Favor PostgreSQL (RDS PostgreSQL if independently selected for AWS hosting, or another managed/local Postgres) for future normalized ownership/grants, idempotent webhook intake, queue leasing/fencing, ordered events, evidence references and relational analytics. Preserve variable AI proposal/review metadata in bounded JSONB where useful; keep large immutable evidence in private object storage. Avoid coupling database-engine selection to a cloud vendor.

**Why:** V2's state transitions and ownership constraints are relational, not an unstructured chat log. PostgreSQL transactions and row locking support narrow concurrent claims plus event writes, and foreign/unique/check constraints make relationships explicit. MongoDB supports ACID transactions and is sensible for the existing nested review documents; no universal performance claim is made. Migrating identity and queue while validating live OAuth would obscure the current integration evidence and risk breaking grants.

**Alternatives:** Keep MongoDB as sole store (possible with indexed atomic claims and transactions but requires new queue semantics and app-level relationship validation); keep SQLite indefinitely (single-host coordination/file limits); add a separate distributed queue prematurely (more infrastructure and atomicity complexity); migrate immediately to RDS (cost, credentials, operator approval, migration/rollback tests not yet in place). Evaluate workload benchmarks and actual hosting constraints before selecting a managed provider.

**Validation/next gate:** [Persistence roadmap](docs/persistence-roadmap.md) inventories actual models, proposes a relational schema, and specifies migration, lease/transaction, identity mapping, backup/restore and benchmark gates. This is a documented recommendation, not an implementation or purchase.

## ADR-058 — Confirm hosted acceptance image with disposable external CI

**Decision:** Mark the hosted image's synthetic container smoke and regression gates passed at their exact code revisions. Do not convert these tests into claims of live OAuth, Atlas connectivity, or public GitHub delivery. The next step is owner-controlled hosting and credential provisioning following the runbook.

**Validation:** [Hosted image 52750123469](https://github.com/keshav-const/ProjectX/actions/runs/52750123469) passed on `8917675`: production Docker image booted, received one signed synthetic delivery and deduplicated it, persisted only one inbox row and zero jobs, and private port 8001 was not exposed on the container interface. [Chromium 52749404001](https://github.com/keshav-const/ProjectX/actions/runs/52749404001) and [runsc 52749404340](https://github.com/keshav-const/ProjectX/actions/runs/52749404340) passed on `97d7def`, including hosted-mode authorization/mutation refusal. See the [checkpoint](docs/phase3-validation.md). The alternatives remain as in ADR-056/057; no paid provider has been selected or provisioned and no security approval for hosted execution is implied.

## ADR-059 — Isolate application identity persistence before changing database engines

**Decision:** Keep the working MongoDB implementation behind a small `IdentityStore` contract with three operations: resolve a persisted owner from a verified GitHub ID and profile, validate the store's owner ID format, and verify the exact owner/provider pair plus uniqueness. Auth.js and the acceptance proof route depend on that contract through `lib/identityPersistence.ts`; `lib/mongoIdentityStore.ts` retains the Mongo-specific ObjectId and duplicate-key race behavior. The profile passed to the store contains no OAuth access token. There is one active adapter, no automatic fallback, no new test login and no database selection via a browser request.

**Why:** The owner is considering PostgreSQL-first development and has not recovered the legacy database connection. OAuth identity validation and persistence are different responsibilities. Moving the storage-specific operations out of the callback and proof route makes a future SQL adapter replaceable at one composition point, while preserving the exact current session owner IDs and access checks. It also lets us exercise the duplicate-insert and persistence-failure paths before credentials exist.

**Alternatives:** Rewrite the full OAuth flow alongside the database migration (unnecessarily risks changing provider/session security), add a full ORM/repository framework for all legacy reviewer data at once (too broad for this step), or make a temporary Mongo-free login that returns a synthetic owner (not real persisted authorization). Retain the current store until a replacement has real database and migration tests. The hosted configuration still requires a Mongo-specific grant format; it is not yet provider-neutral, nor are the legacy reviewer routes.

**Validation:** TypeScript typecheck, all eight focused identity/session tests and the full 37-test application regression suite passed locally. The authenticated Chromium workflow now also runs that regression suite and triggers on unit-test edits. New tests use injected persistence operations to cover initialization-before-upsert, the unique-key race with non-inserting retry, unavailable DB or missing/invalid owner failure, and exact owner/provider/unique-index verification. These verify adapter behavior, not the actual database provider. No new live service, SQL schema, or database credentials were created.

## ADR-060 — Reconsider the order of persistence migration and hosted acceptance

**Decision status:** Recommended next sequence for a fresh V2 environment, not a cutover. ADR-057's original Mongo-first sequence assumed usable legacy infrastructure. The owner reports losing the original connection configuration and asks whether a new MongoDB is worth provisioning before a planned PostgreSQL migration. Do not create a temporary Atlas cluster solely for V2 acceptance. Prefer SQL schema/adapter development and real disposable PostgreSQL tests before owner-provisioned live OAuth and webhook testing. Confirm legacy reviewer data retention requirements before switching identity format or migrating existing data. Keep the existing Mongo/SQLite path and hosted runbook available as a compatibility option.

**Why:** Provisioning two databases to validate the same new environment adds configuration and retesting without improving the final proof. PostgreSQL's constraints, transactions and row-locking primitives align with the new graph of ownership, repository grants, deliveries, jobs, attempts, events and evidence. A MongoDB connection string is not a dependency for developing or testing that SQL path; generated GitHub profiles and signed synthetic events can exercise most behavior in CI. Real OAuth, actual GitHub delivery and durable hosted acceptance still require the owner's endpoint and credentials and remain unchecked. Loss of local credentials is not permission to discard original records.

**Alternatives:** Complete live testing with the existing Mongo store if preserving legacy environment continuity is essential (valid, but new intermediate provisioning adds work); migrate only the SQLite queue and keep Mongo permanently (leaves two authoritative stores and cross-store identity consistency to manage); switch everything immediately without compatibility or rollback tests (risks reviewer history, owner grants and auth). Prefer small, separately validated steps: identity contract, real SQL migrations, SQL identity, queue/intake transactions, reviewer compatibility, then live acceptance. Choose RDS versus a lower-cost standard PostgreSQL provider separately, only after the necessary deployment requirements and costs are known.

**Validation and implications:** The [revised persistence roadmap](docs/persistence-roadmap.md) specifies the gates and recognizes Mongo-specific dependencies that remain in hosted configuration and the legacy reviewer. ADR-059 is the first non-disruptive implementation step. No database, identity format, deployment or phase completion flag has been switched. Existing static live App evidence remains valid for its tested revision. Offline planning and credential-free development can continue; no hosted or untrusted witness execution is authorized.

## ADR-061 — Use standard PostgreSQL; Supabase for development, RDS as a later hosting option

**Decision:** The owner approved PostgreSQL and indicated Supabase is preferred for initial remote development, with RDS PostgreSQL a possible later production destination. Use standard PostgreSQL 16+ SQL, native drivers and a private application schema. No Supabase Auth, PostgREST dependency, provider-specific database API or extension is needed. Continue Auth.js and the existing GitHub App scope/security model. Prefer disposable CI PostgreSQL for correctness tests and optional native/local PostgreSQL for offline development. No live provider account, paid resource or legacy data deletion has been authorized.

**Why:** The owner's Mac has limited RAM, so hosted development reduces local database resource use. Supabase and RDS are deployment/operations choices around the same engine, not different persistence models. Provider-neutral migrations, UUID ownership and explicit role privileges reduce coupling when moving. A compatible database version, tested schema/data transfer, role recreation, TLS, network policies, backup/restore and cutover verification are still required; moving is not only a URL change.

**Alternatives:** Full Supabase local stack (unnecessary ancillary services and RAM); managed DB with browser-facing service-role credentials (overbroad access); RDS from day one (AWS networking, budget and operational overhead before proof); native SQLite indefinitely (single-host coordination). Native local PostgreSQL is valid but optional. See [development and deployment guide](docs/postgresql-development.md) for exact distinctions and connection modes.

## ADR-062 — Establish versioned, private PostgreSQL identity migrations and a disposable real-engine gate

**Decision:** Add a narrow, operator-run Python migration tool using Psycopg 3 and checked-in SQL. PostgreSQL 16+; CI validates versions 16 and 17. Schema-qualified DDL in `projectx`, no extension dependency, no public privileges, a numbered SHA-256 migration ledger, transaction-scoped advisory lock, bounded lock/statement times, and all pending migrations plus ledger changes in one transaction. Reject edited/missing/future history. Require explicit connection and verified TLS remotely. The migration role is distinct conceptually from runtime roles; actual least-privilege DML grants will be developed with the adapters. No DDL runs on app startup. First migration creates users, canonical repository identity and owner-specific installation grants with UUIDs, unique GitHub ID, optional unique legacy Mongo ID, foreign keys and a composite grant key for future inbox ownership.

**Why:** The web and Python tiers need the same durable schema. Explicit SQL makes integrity/concurrency semantics inspectable and portable; checksum validation detects drift. Advisory locking prevents two deploys racing initial DDL. Atomicity means failed upgrades do not leave an applied ledger entry or half-built tables. Identity is highest priority because the OAuth callback and future grants must agree on one stable owner ID. Unique constraints alone do not enforce full authorization or immutability; later tested adapters must bind exact owner, prevent unauthorized grant mutations, and honor revocation tombstones.

**Alternatives:** Manual SQL dashboard edits (no repeatable history); Prisma/Alembic now (valid migration frameworks, but a cross-language shared schema and small explicit SQL history do not require a full ORM today); unversioned auto-create on app startup (race and unnecessary DDL privileges); using Supabase-specific migration APIs (locks operator workflow to one provider). Keep the migration dependency opt-in and independent of the existing Mongo/SQLite application.

**Validation:** Four local tests passed for contiguous/checksummed history, drift and missing/invalid migrations, and explicit remote TLS rules. Local environment lacks a real PostgreSQL engine/driver, so three destructive integration tests are skipped locally and run only against an explicitly named disposable loopback database in GitHub Actions. The matrix checks fresh apply/no-op repeat, unique/foreign/check constraints, private schema, competing migration connections and transactional rollback/upgrade history. Do not claim live SQL or provider acceptance until those runs pass. No database connection, OAuth cutover, or legacy migration has been performed.

**Observed CI checkpoint:** [run 52994734244](https://github.com/keshav-const/ProjectX/actions/runs/52994734244) passed both PostgreSQL 16 and 17 jobs at `01b118a`, including the real transactional migration/constraint tests. This validates the first SQL migration against disposable engines, not a Supabase/RDS connection or live application.

## ADR-063 — Persist signed intake metadata, revocations and pinned index references relationally

**Decision:** Add a separate append-only migration for the existing signed webhook inbox, split installation-wide and repository-specific revocation tombstones, content-addressed artifact metadata and PR source-index references. The webhook row uniquely constrains both delivery identity and raw-body digest and foreign-keys the exact installation/repo/owner grant. Issues require null refs; supported same-repo PR events require both 40-hex pinned revisions. The source index uses a composite foreign key to the delivery's exact owner and both immutable pins, a validated base/head selector and a generated commit column; it cannot reference another owner, the wrong revision, an issue-only row or an unknown artifact. Artifact rows contain digest and bounded byte count only; no source/report payload or public URL. Tombstones intentionally outlive removed grants and use separate tables rather than SQLite's sentinel repository 0.

**Why:** A cross-tenant or revision-mismatched index must not become a valid relational reference solely because the application supplied a plausible ID. Database-enforced foreign keys provide defense in depth, unique keys make replay collisions explicit, and independent tombstones preserve negative authorization history. A duplicated immutable pin pair in index reference rows is deliberate so the database can verify it with one composite FK and derive commit_sha. Referenced artifacts cannot be deleted through an ordinary FK-protected deletion. Digest metadata alone neither authorizes reads nor proves actual evidence exists.

**Alternatives:** Keep the entire event or index in JSONB (poor relational integrity and duplicate handling); normalize PR revision rows into a separate child relation (valid, but changes the existing two-pin inbox shape and requires adapter transactions to ensure both roles); use a trigger to validate every index insert (more hidden behavior than the declarative composite key); retain one revocation table with sentinel repository ID 0 (works in SQLite, less explicit in typed SQL). We keep application checks for signature, repo name, grant freshness, revocation, authorized reads, byte integrity, capacity, and collision handling. The SQL adapters must serialize revocation/intake and deny stale grants; a table alone is not proof that those operational semantics are implemented.

**Validation:** Local credential-free migration-history tests pass; the real PostgreSQL matrix will validate upgrade from actual migration 0001 with preserved identity/grant, duplicate digest/delivery, wrong owner, malformed revision, issue-only/wrong-pin index rejection, artifact reference integrity and independent tombstone retention. Existing service remains Mongo/SQLite; no remote database data or credentials, no new execution privileges.

**Observed CI checkpoint:** [run 52995103446](https://github.com/keshav-const/ProjectX/actions/runs/52995103446) passed both PostgreSQL 16/17 jobs at `395dbf9`. The real upgrade and inbox/index constraints passed; no SQL-backed inbox endpoint was started.

## ADR-064 — Define fixture-only queue, attempt fencing and event schema before worker cutover

**Decision:** The third migration introduces jobs with a UUID, immutable owner-scoped idempotency key/request hash, bounded fixture enum, JSONB request, state/attempt limits, active claim token/lease, cancellation, deterministic verdict and digest reference. Attempt records have a stable sequence number and globally unique claim token; an active job references the exact attempt tuple and each job has at most one running attempt. Completion requires a verdict and an existing artifact metadata reference; failure requires a bounded error code. Non-running jobs have no active claim or lease. Separate ordered event rows support cursor replay. Partial indexes support queued claims and running lease expiry, owner queries and reference-safe cleanup. The migration does not implement or enable a distributed worker or any new execution inputs.

**Why:** The database should reject structurally invalid state and cross-job claim references, even if an adapter has a bug. Native UUIDs and timestamptz preserve strongly typed identity and database time; the API adapter must preserve current wire formats (including fixture job IDs as needed). A queue claim can insert an attempt, update the job and append an event in one transaction under a row lock; expensive execution happens after commit. Fencing must compare job, claim token and lease at every mutable operation. The verdict stays independently derived from actual evidence, not LLM confidence or a row's mere existence.

**Alternatives:** JSONB for the entire job lifecycle (harder to constrain and index); use only an in-memory queue or Redis as an additional source of truth (more coordination complexity); implement an external broker now (not justified by measured workload); global advisory lock around execution (prevents concurrency); derive state exclusively from event sourcing (higher reconstruction complexity for our narrow queue). Start with normalized durable state and attempt/event history, add budget/accounting and real execution infrastructure only after their own gates.

**Validation:** Local migration-history/configuration tests pass. Real CI tests apply 0003 over the preceding real migrations, retain data, prove owner-scoped idempotency, invalid-state/failure-closed constraints, exact claim token/attempt reference, evidence FK and cursor order, and exercise two independent SQL transactions using `FOR UPDATE SKIP LOCKED` while the first holds the oldest job row. These are schema and SQL primitive probes, not the runtime adapter. Still implement capacity under concurrency, transitions/fencing, lease renewal and recovery, cancellation, retention, artifact byte verification and least-privilege roles; no production claims or arbitrary sandbox permission.

**Observed CI checkpoint:** [run 52995520097](https://github.com/keshav-const/ProjectX/actions/runs/52995520097) passed at `68bc69a` on PostgreSQL 16 and 17 (12 tests per engine, zero skipped). The independent-connection claim probe held the oldest row lock while another transaction claimed a different queued job, then committed two distinct attempts. This validates the schema and SQL primitive, not a deployed queue adapter or lease/fencing execution. Existing local application regression: 37/37 passed; service suite: 34 discovered, 33 passed, one gated live runsc test skipped. No Supabase, RDS, real OAuth or live webhook credentials were used.

## ADR-065 — Start Phase 4 as a planning-only, two-revision context layer

**Decision:** The owner requested Phase 4 development now. Keep Phase 3 live/provider and PostgreSQL runtime gates open; add a separate Python `investigation_planner` package without routing any planner output to the web API, queue or execution worker. From two operator-verified source snapshots of distinct explicit known-good/suspect revisions, recompute blob identities, validate paths and bytes, re-use the existing static index, retrieve bounded exact full-line citation spans on both sides and digest the context. Selection uses deterministic lexical overlap, max four spans per revision, 24 lines/2 KiB per span and 4 KiB issue text. Omit ambiguous line terminators rather than report incorrect lines. The existing acquisition adapter, not a partial blob list, establishes Git tree membership. Neither the model nor a PR base may choose the known-good revision.

**Why:** An AI investigator must distinguish source observation from speculative explanation; exact content-bound citations and a context digest give us a reproducible model input and later validation target. A separate planner supports safe progress and credential-free evaluation without broadening the public fixture-only investigation API or pretending a sandbox security sign-off. No model/provider access or generated code is involved in this commit.

**Alternatives:** Retrieve all source or use vector search now (cost, privacy, indexing complexity and no measured benefit yet); allow the LLM to cite arbitrary lines or tools (unverified context); select the base ref automatically (not necessarily known-good); implement pipeline inside current SQLite/hosted API (premature cutover and exposure). Lexical retrieval is intentionally limited; test abstention, then benchmark later. See [Phase 4 planner design](docs/phase4-planner.md).

**Validation:** Five local focused tests cover deterministic balanced retrieval, exact blob/line provenance, mismatched/unsafe/colliding paths, revision/repository constraints, byte/span budgets, no fallback on irrelevant input, ambiguous line terminators, TypeScript static parsing and prompt-injection text retained only as data. Dedicated credential-free CI will run this suite. No external egress, live OAuth/webhook, SQL runtime cutover or new sandbox capability.

## ADR-066 — Require strict, data-only hypotheses and bounded witness specifications

**Decision:** Introduce the immutable Pydantic `phase4-plan-1` proposal contract. A model may return up to three hypotheses or explicit abstention; each hypothesis links 2–4 offered citation IDs covering both revisions and a descriptive scenario, expected behavior, fixed runtime/test selector and suspect target citation. Validate the exact context digest, citation membership, roles, unique hypotheses and IDs, target runtime, existing selector policy, strict shape/string limits and raw JSON budget. Reject duplicate keys/non-JSON constants and additional fields (including code, commands, paths, tools and verdicts). Provide a structural JSON Schema subset for provider output, then enforce full local validation. No comparator, model claim or prose triggers execution.

**Why:** A schema alone does not guarantee factual grounding. Citation IDs let the backend resolve exact verified coordinates without believing model-supplied filenames or line numbers. A test specification states what should be tested without permitting the model to control a host command. Explicit abstention is preferable to hallucinated confidence.

**Alternatives:** Free-text LLM explanation (hard to audit/validate); arbitrary generated test source and shell tool calls (unsafe until independent execution gate); provider-only validation (does not know our snapshot/citation semantics); force a hypothesis even when context is insufficient (false certainty). Retain the existing deterministic engine and separate human review.

**Validation:** All 11 focused planner tests pass locally, including valid proposal, fabricated/mismatched/duplicate citations, one-sided grounding, wrong target/runtime/selector, unsupported fields, output budget, malformed JSON, abstention and structural provider schema. See [Phase 4 planner](docs/phase4-planner.md). Live LLM and hosted execution remain untested and disabled.

## ADR-067 — Bound model requests behind a provider interface; no implicit egress or retries

**Decision:** Implement an asynchronous planning protocol and a bounded coordinator: default two attempts, 1,800 output tokens/request, 32,000 cumulative metered tokens, 35s wall deadline; max configuration bounds and conservative prompt-byte reservation. No call when either revision is missing. Retry only metered invalid proposals, passing a fixed validation code and original pinned context. Stop on provider failure, unknown usage, timeout or budget violation. Optional OpenAI Chat Completions adapter requires explicit operator consent to source egress, model selection and private credential; fixed TLS endpoint with no redirects, no tools, no automatic retries, strict JSON schema, `store:false`, bounded response and usage/finish/refusal checks. Production composition disables environment proxies. No source or provider error logs. Provider API is not called by any web/worker route.

**Why:** Full autonomous agents can consume unbounded cost, expose code, and create unsafe execution paths. The protocol enables deterministic tests and future model comparison; the budget and failure classifications are independent of the chosen model. Input byte reservation is not an exact tokenizer or guaranteed billed-token cap: completion caps are sent to the provider and actual metering is checked after a call. Unknown-usage failure must stop to avoid compounding costs. Prompt instruction/data separation is defense in depth, not proof against prompt injection; exact local validation and no tools/execution are the enforceable boundary.

**Alternatives:** LangChain/LangGraph autonomous tool loop (not justified until simple behavior is evaluated and no untrusted execution approval); use existing generic reviewer retry function (would obscure planner-specific metering and retry semantics); provider-only response schema (insufficient grounding); select or upgrade a model automatically (cost and compatibility drift). Reuse the existing Chat Completions API family rather than migrate the reviewer to a new provider surface. See [planner runbook](docs/phase4-planner.md).

**Validation:** 16 focused tests pass locally. Scripted replies show metered retry with fixed code, no context/abstention/attempt/time/token budget cases, and unknown usage stop. Mock HTTP transport verifies outbound endpoint, explicit consent, structured-output request, no tools, output cap, usage, refusal, redirect, size and malformed usage refusal with no automatic retry. No API key, real model, actual provider tokenization or cost claim; no hosted execution.

## ADR-068 — Bind explicit fixture review to deterministic execution evidence

**Decision:** Add an immutable local review binding with exact context/plan digest, selected hypothesis, two commit IDs, witness SHA-256, runtime, selector, repeats and timeout; require explicit approval and validate proposal/selector before binding. Correlate only an in-process current runner report in trusted-local mode, verify reviewed fields, strict role/commit/attempt coverage and assertion signatures, recompute verdict via `investigator.engine.classify`, refuse conflicting labels. Return report/binding digests and per-role status counts, no raw logs. Add an opt-in fixture demo that builds its own Git repository from existing fixed Python/TS source and witnesses, uses scripted model output, and stops before execution without explicit approval. The binding is metadata only, not a cryptographic signature or permission to run arbitrary code.

**Why:** The verification layer must not let the planner substitute refs, test selector, witness content or evidence labels after review. Reuse the independent execution classifier instead of asking an LLM to interpret success. A real fixture execution demonstrates the end-to-end chain without violating the untrusted execution gate. A report digest correlates bytes but does not establish authenticated origin or causal attribution.

**Alternatives:** Execute raw LLM-generated code (prohibited pending independent sandbox review); accept a PR base or model verdict as proof (invalid); store raw logs in model feedback (privacy and prompt-injection risk); use only simulated observations (less evidence than real fixture execution). Human approval in a hosted environment still requires persisted authenticated approval, signed artifact/provenance and sandbox policy. See [planner runbook](docs/phase4-planner.md).

**Validation:** Nineteen focused tests pass locally; both real original synthetic Python/TypeScript Git fixture executions observe two known-good passes and two same-signature suspect assertion failures, without model credentials or user-repo code; unapproved demo does not execute. Negative tests reject unapproved/mismatched selector, wrong witness/revisions/mode, duplicate attempt, invalid signature and mismatched verdict; mixed timeout remains inconclusive. These are trusted-local synthetic executions, not gVisor security acceptance or live LLM evidence.


## ADR-069 — Share one planning-session budget across evidence-guided follow-up

**Decision:** Add an in-memory session allowing one initial pass and at most one follow-up after independently correlated, reviewed trusted fixture evidence. Reproduction terminates planning; only not-reproduced/inconclusive outcomes can produce another proposal using the remaining attempts, cumulative reported token budget and original monotonic deadline. No fresh budget, raw log forwarding, implicit review or automatic execution. Match context, proposal, revisions, hypothesis and selector before processing feedback; forbid an exactly unchanged witness specification. New prose is not proof of distinct executable behavior. Preserve local failure codes and unknown-usage state.

**Why:** An evidence-guided agent should revise its proposal rather than repeat the same unsupported test or keep expanding cost. Observed verdicts are independent of the model. A single short deadline also includes review/execution wait in this offline prototype; hosted human review will need a separate durable wait policy and transactional accounting, not an in-memory session.

**Alternatives:** Reset budget on every hypothesis (unbounded cumulative cost); unlimited multi-agent planning or automatic execution (unsafe before security acceptance); send stdout/stderr to the model (data leakage/injection); let the model confirm its own hypothesis (no independent evidence). Use a narrow deterministic feedback interface and fresh review instead.

**Validation:** Focused session tests use scripted proposals and synthetic reports: cumulative accounting, sanitized feedback, stop on reproduction/budget exhaustion, inconclusive result, wrong binding, expiry, unchanged specification and duplicate session operations. The separate Step 4 real trusted fixture workflow passed on [run 53110768681](https://github.com/keshav-const/ProjectX/actions/runs/53110768681). See [planner runbook](docs/phase4-planner.md) and [roadmap](docs/roadmap-v2.md). Live model quality, general witness execution, hosted approval, PostgreSQL runtime and Phase 3 external acceptance remain pending.

**ADR-069 validation checkpoint:** The final implementation tree passed [Phase 4 CI run 53111167205](https://github.com/keshav-const/ProjectX/actions/runs/53111167205) (23 planner tests); all four earlier incremental planner workflows passed. Local regression suites passed 149 tests total with 12 opt-in live tests skipped; TypeScript typecheck and both standalone trusted fixture demos passed. See the [offline validation checkpoint](docs/phase4-planner.md#offline-validation-checkpoint) for test breakdown and links. No changes to hosted runtime or security acceptance status.

## ADR-070 — Resolve fresh OAuth owners atomically in PostgreSQL

The owner-only acceptance profile can select PostgreSQL explicitly. Auth.js retains its provider and encrypted cookie. A server-only pg pool uses a parameterized upsert keyed on the immutable numeric GitHub ID. RETURNING supplies the same UUID even during racing first logins. Profile changes leave ownership unchanged. Proof checks both identifiers and the database uniqueness constraint. A backend marker invalidates cookies across profile changes. Existing unmarked sessions belong to the legacy profile.

A pre-insert lookup would race. Dual writes would need reconciliation and a legacy mapping. We keep the Mongo reviewer separate and fail closed on connection errors. Four connections per pool bound local concurrency. Remote TLS requires certificate verification. PostgreSQL 17 locally passed twelve simultaneous resolutions, rename, wrong-owner and connection failure probes. The real OAuth consent flow still needs a hosted callback. See [development guide](docs/postgresql-development.md).

## ADR-071 — Keep one signed webhook parser and persist the inbox transactionally

Share signature, allowlist, event and same-repository PR validation across both backends. PostgreSQL checks the configured owner, immutable repository and installation IDs, canonical repository name, SQL grant and both revocation tables. A transaction-scoped advisory lock serializes writes against the global 5,000 delivery cap and revocation changes. Delivery IDs and body digests each deduplicate, with conflicting matches rejected. Listing applies access and tombstones before the limit in a single query.

Separate parsers risk policy drift. A unique index alone cannot enforce global capacity. The short lock trades throughput for a simple invariant at development scale. Tests on PostgreSQL 17 race six signed deliveries, restart the adapter, check conflicting digest/ID pairs, deny mismatched owners and preserve both kinds of revocation. These generated requests do not establish actual GitHub HTTPS delivery.

## ADR-072 — Fence PostgreSQL fixture execution with expiring attempts

Claim the oldest available row with FOR UPDATE SKIP LOCKED, commit a unique token and attempt with its event, then release the transaction before execution. A separate short advisory lock covers submissions and retries because both consume shared capacity. A 30 minute lease accommodates the current maximum of ten 120-second attempts plus setup. Completion checks the token and database time again after artifact registration. Cancellation takes precedence. Recovery marks only expired attempts interrupted and requires explicit retry. The worker checks periodically as well as at startup.

A process-only lease cannot identify stale database writes. Heartbeats would accommodate variable workloads but add a recovery protocol. The fixed lease has a delayed recovery cost and should be revisited before longer workloads. The private artifact filesystem and local worker lease still constrain this to one host. No public execution profile is enabled.

Real PostgreSQL 17 tests race six submissions and claims, simulate expiry and stale completion before and after retry, check ordered cursor events, capacity, owner isolation, cancellation and evidence mismatch. A real trusted Python fixture completed through run_one with a reproduced verdict.

## ADR-073 — Select SQL storage at the service boundary and protect the artifact root

FastAPI selects the PostgreSQL inbox, pinned index and job adapters as a group, with explicit legacy selection by default. Preflight reads the expected schema. Unknown backends, missing DSNs and mismatched storage roots fail closed. The hosted SQL intake permits inbox operations only. Index publication checks immutable PR coordinates and rechecks the grant under the revocation lock. Reads require current authorization and verify the artifact digest and revision.

Mixing SQLite and PostgreSQL references could let legacy orphan cleanup delete live SQL evidence. A separate marked root prevents that failure and preserves rollback. A database transaction never spans GitHub acquisition or artifact reads/writes. Orphans are possible until SQL-aware retention is added. PostgreSQL 17 tests verified signed HTTP delivery, tamper rejection, application restart, job API persistence, intake-only refusal, wrong owner, wrong revision and revocation of indexed context. The existing service suite passed with one opt-in skip.

## ADR-074 — Split database privileges by process

Use five non-login roles for identity, webhook intake, private job API, offline index publication and worker completion. Bootstrap separately from schema migration because managed operators may delegate role administration independently. Unique runtime logins inherit only their process grants. A single application superuser would let a webhook process alter evidence or clear revocations. The service still owns row-level authorization.

On PostgreSQL 17 the restricted role test performed a real identity upsert, intake/read, submission, claim, artifact completion and event read. PostgreSQL rejected intake reads of user profiles, tombstone deletion, API verdict changes, worker request changes, indexer deletion and login access to jobs. No role was provisioned in a remote account.

## ADR-075 — Operate the owner-only hosted intake with two SQL credentials

The supervisor forwards only the identity login to Next.js and only the inbox login to FastAPI. Require distinct credentials, the same verified TLS target and canonical UUID grants. Keep the migration, worker, provider and App private key outside the acceptance image environment. The legacy profile retains its separate root. A single combined login would give the public web process direct write access to webhook and revocation tables. The separate owner-approved SQL grant prevents a configuration-only repository reassignment.

The production Next.js build with a private FastAPI process passed the PostgreSQL 17 loopback integration using restricted login roles, seeded encrypted Auth.js cookies, owner proof, legacy cookie rejection, blocked job creation, public signed ingress and authenticated deduplicated inbox. No live consent, external webhook, managed TLS endpoint or deployed SQL container has been tested. See [hosted setup](docs/phase3-hosted-setup.md).

## ADR-076 — Isolate a one-request live model check from execution

The operator command accepts only an existing synthetic fixture name and explicit consent. It builds the same pinned fixture context as the demo, permits a single provider call, reports aggregate metering and checks for the expected suspect symbol and runtime. It cannot accept arbitrary source, execute a proposal or print raw output. This keeps model transport and basic grounding measurable before any private repository egress. A target match on one synthetic example cannot establish reasoning accuracy. Scripted tests verified refusal without opt-in, metered malformed replies, one-call enforcement and target detection. The live provider remains untested because this environment has no operator credential or model selection.

## ADR-077 — Record one authenticated decision and one redemption per fixed fixture

Bind the owner UUID, exact review manifest digest and decision in PostgreSQL. Separate insert-only decision and redemption rows prevent approval replacement or two concurrent consumers. A database-clock 24 hour window is a development default for review, separate from the 35 second model budget. Rebuild the manifest before consuming and verify it again inside the runner. Only the two original fixtures are eligible. The intake-only profile exposes no approval routes.

An in-memory flag cannot survive restart. Holding a transaction open across human review or execution would exhaust connections. Committing redemption before execution means a crash may consume an approval without a result. This deliberately requires new review for another attempt. It does not guarantee exactly-once execution. The private API authenticates existing service assertions. Full browser approval, generated tests, signed evidence and durable model accounting remain separate work.

PostgreSQL 17 passed 23 database tests, including restart, competing decisions, wrong owner/digest, duplicate fields, changed manifest, rejection, expiry, repeated consumption and actual approved Python reproduction. The production HTTP test passed again with the fourth migration.

### Validation record for ADR-070 through ADR-077

All five [workflows on 8999d58](docs/phase3-validation.md#verified-github-actions-results-on-8999d58) passed. The two database versions each ran 23 Python database tests and three Node identity tests. PostgreSQL 17 also ran the production HTTP test with restricted logins. Local suites passed 40 Node tests plus the separately enabled database sign-in test, 56 investigator tests, 33 service tests, 25 planner tests and 23 database tests. Twelve local isolation tests required the dedicated runner and passed there. No managed account was provisioned, no legacy data changed and no live OAuth, webhook or billable model request was sent. The hosted SQL profile is ready for owner configuration. The existing reviewer and default persistence backend remain unchanged.

## ADR-078 — Check the development session pooler before provisioning

The owner configured the supabase-dev environment for projectx-v2. The branch-only workflow requires the owner, exact branch, exact check commit message and a workflow file change. Manual dispatch registration would require a default-branch change. Only the final probe step receives PROJECTX_DATABASE_ADMIN_URL. It validates the approved username and endpoint fingerprint, forces certificate and hostname verification, opens a read-only transaction and checks server version, role administration and migration history. The fingerprint excludes credentials and identifies the intended pooler route. The endpoint itself is shared. Errors expose fixed categories only.

A general push trigger would repeatedly access administrator credentials. Running the disposable test suite on a hosted database could destroy data. The hosted check runs only read-only queries. Offline tests cover encoding, target confusion, TLS downgrade and redaction. The check grants no runtime access.

## ADR-079 — Scope a verified public Supabase CA to the pooler

The [initial probe](https://github.com/keshav-const/ProjectX/actions/runs/53282396977) stopped at certificate verification with the runner's system CA set. [Supabase TLS guidance](https://supabase.com/docs/guides/platform/ssl-enforcement) identifies the [public 2021 root](https://supabase-downloads.s3-ap-southeast-1.amazonaws.com/prod/ssl/prod-ca-2021.crt). The checked-in public certificate contains no private key. Pin its file checksum, verify its self-signature and retain verify-full. The DER SHA-256 fingerprint is 807025ad50d4ed219d2c9c7d299c004f824eb00cf7f65afef607d07b72e6cafa. Review replacement before expiry on 2031-04-26. A downgrade to encrypted-only connections would lose endpoint authentication. The negative test rejects root replacement.

## ADR-080 — Inspect the negotiated client connection

The second probe failed after the certificate fix. The pinned driver exposes ssl_in_use on pgconn. The higher-level ConnectionInfo lacks that attribute. Querying server-side pg_stat_ssl would describe the pooler's upstream connection. Check the actual client socket and test refusal on a real disposable plaintext session. No change to verify-full.

## ADR-081 — Provision the fresh development schema and grants atomically

[Read-only probe](https://github.com/keshav-const/ProjectX/actions/runs/53282746470) verified PostgreSQL 17 with four pending migrations. A separate grants command could strand a migrated database after a role collision. Reuse the migration transaction and advisory lock, require a new schema, and let PostgreSQL reject existing role names. Verify the ledger, table count, group privileges and service boundaries before commit. This deliberately rejects a second bootstrap. Routine upgrades continue using the idempotent migrator.

Leave px_web and px_intake NOLOGIN until the owner can store separate passwords directly at the host. CI-generated passwords would need a second secure delivery channel. The disposable regression test simulates a collision on the final role, checks rollback, verifies successful grants, refuses replay and catches an extra users grant.

## ADR-082 — One owner push for development provisioning

Restrict the write operation to the first run of the exact owner push following 29a941c on projectx-v2, using the existing protected environment. A failed read-only preflight stops before a write session. Recheck TLS and principal on that session. After commit, reconnect read-only to verify durable state. A post-commit failure requires inspection, never automatic retries. No live fixture writes, login passwords or recurring administrator jobs.

## ADR-083 — Retire the provisioning step after durable verification

[Run 53282976391](https://github.com/keshav-const/ProjectX/actions/runs/53282976391) committed four migrations on PostgreSQL 17 and verified the ledger and role boundaries on a fresh connection. Replace the one-time write step with a single owner-triggered read-only verification. Keeping an ongoing administrator CI job increases exposure. Remove the environment secret after verification. The operator guide documents activation, separate passwords and suspension. OAuth and webhook delivery still need application-level acceptance.

## ADR-084 — Keep the Supabase pooler CA scoped to SQL

The initial preflight showed that system trust alone could fail. Bundle the same public CA in Docker. For Supabase poolers only, supply it to the Node PostgreSQL socket and the intake process via libpq. Process-wide Node trust would affect GitHub API and OAuth HTTPS. Require matching project suffixes, px_web and px_intake on port 5432 in this hosted profile. Non-pooler databases retain their existing trust settings. Synthetic configuration tests cover wrong role, project, port, hostname suffix and secret separation. Real service login still depends on account activation.
