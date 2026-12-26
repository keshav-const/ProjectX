# Phase 2 validation checkpoint

Date: 2026-12-26. Feature branch: `projectx-v2`. Tested implementation: `c3a6f87` (remote tree matched local tree exactly). No hosted execution endpoint, deployment or untrusted execution approval.

## Results

| Check | Observed outcome |
| --- | --- |
| Python 3.12.16 unittest discovery | 43 discovered: 39 passed, 4 live-worker tests explicitly skipped |
| Node v24.24.0 test suite | 14 passed |
| TypeScript typecheck | Passed |
| Focused ESLint on changed viewer/parser | Passed |
| Next.js 16.2.4 production build | Passed; 12 static pages, including `/investigations`, generated |
| Python synthetic demo | Reproduced: pass, assertion_failed, pass, assertion_failed; actual report accepted by browser parser |
| Native TypeScript synthetic demo | Same differential pattern; actual report accepted by browser parser |
| Missing Docker candidate demo | Exit code 2, explicit no-fallback error, no report produced |
| Full repository lint | Four pre-existing errors and one warning; not introduced by Phase 2 |
| Live Docker/runsc enforcement | **Not verified**. Docker/runsc unavailable in current workspace; bubblewrap network namespace initialization was denied |

Existing lint debt: state-in-effect in `app/repos/[id]/behavior/page.tsx`, `components/RepoPicker.tsx`, and `components/SignInChoice.tsx`; unescaped entity in `app/repos/page.tsx`; unused `_access` warning in `lib/github.ts`. These paths were outside the Phase 2 work. Authentication, LLM-provider access and live MongoDB behavior were not tested here.

## Incremental delivery

All commits below were independently committed and published before the next milestone; remote author and committer are both `keshav-const`.

1. `7a2cdba` — threat model and release gates.
2. `c37d2de` — bounded process lifecycle.
3. `6eb239b` — validated input snapshots.
4. `d6d5dc8` — native TypeScript runtime and report schema.
5. `fad4019` — immutable candidate isolation policy.
6. `1841e07` — disposable transport and cleanup.
7. `03a0335` — experimental backend and evidence labeling.
8. `c3a6f87` — demos and opt-in live probes.

## Release status

The local reproduction functionality and candidate control-plane code are implemented. Candidate isolation enforcement is **experimental, unverified and blocked on a dedicated worker**. The current test suite deliberately does not claim live network/filesystem/resource enforcement from mocked Docker calls. Follow [execution security](execution-security.md) for opt-in probes and remaining resource, egress, cancellation, crash-recovery and provenance gates. Dependency installation, isolated Node execution, signed evidence and multi-tenant job orchestration remain future work.

## Continuation — real dedicated Linux validation

Date: 2026-12-26. The original checkpoint above is retained as historical evidence. Subsequent runs used credential-free ephemeral GitHub-hosted Linux workers; no privileged setup or code execution was attempted on the application server. All tested repositories and dependency fixtures were synthetic.

| Gate | Observed result |
| --- | --- |
| Python and native TypeScript differential, sentinels, output and timeout | [Run 51962641412](https://github.com/keshav-const/ProjectX/actions/runs/51962641412): 5 real tests passed, gVisor release-20261226.0, Python 3.12.16, Node v24.24.0 |
| Offline Node dependency import in real gVisor | [Run 51963249606](https://github.com/keshav-const/ProjectX/actions/runs/51963249606): 6 real tests passed; verified synthetic package imported, differential reproduced |
| Kernel resource limits, bounded child creation, tmpfs writes, controlled egress, cancellation and cleanup | [Run 51963479343](https://github.com/keshav-const/ProjectX/actions/runs/51963479343): all 10 probes passed in 17.608s, final labeled inventory empty |
| Host cgroup v2 measurements | CPU quota/period 100000/100000 (one CPU); memory 536870912 bytes (512 MiB); swap 0; PID limit 64 |
| Runtime image for resource-control run | `sha256:3fe93634d89317e113d653b8b96daaef3be418fd63dd5baf914064743fa76330` |
| Local full Python discovery after journal integration | 67 discovered: 56 passed, 11 live probes skipped (no local Docker/runsc) |
| Node suite, TypeScript typecheck, focused viewer/report ESLint | 16 tests passed; typecheck and focused lint passed |
| Next.js 16.2.4 production build | Passed; all 12 static pages generated |
| Durable controller interruption and planned actual Docker service restart | [Run 51964172714](https://github.com/keshav-const/ProjectX/actions/runs/51964172714): all 11 live probes passed in 17.887s; same daemon ID after restart, stopped container recovered, new job refused while pending, dry-run identified exact container, apply removed it, new witness passed; final labeled inventory empty |
| Runtime image for final live run | `sha256:bc5481836f904faef856bd8672689d189c4674402b04fe55ade19314a0f4b841` |

Controller guest result validation remains deliberately labeled `experimental_unverified`: success on a synthetic fixture is not approval to execute untrusted code. The live cgroup values are configuration/enforcement evidence, not an actual memory-exhaustion or workload performance benchmark. No broad npm graphs, arbitrary package install, multi-tenant worker, automatic AI witness execution, authenticated artifact attestation, or publicly deployed execution endpoint has been approved.

New ADRs 016–023 cover guest runtime separation, CI image provenance, credential-free live validation, offline npm materialization and transport, measured kernel controls, durable worker recovery and independent interruption testing.

The independent recovery test exercises a controller process exit and stopped orphan surviving a planned service restart; it does not establish recovery from a host power loss or active-container daemon crash.

### Published incremental implementation

- `c02c7d4` — isolated TypeScript runtime candidate.
- `2646f02` — traceable dual-runtime image and real Node probe.
- `23666f0` — branch-scoped credential-free live workflow.
- `e8bdc50` — narrow offline dependency resolver.
- `4bf9579` — isolated offline dependency transport and evidence.
- `c0b547c` — actual kernel, egress, disk, PID and cancellation probes.
- `f16a314` — durable intent, exclusive worker lease and independent recovery CLI.
- `b915c82` — real controller interruption and daemon restart validation.

All eight implementation commits were published individually on projectx-v2, with the repository owner's GitHub author and committer attribution. The requested synthetic implementation gates are complete; production security approval is separate and remains blocked. No merge or deployment is performed by this checkpoint.
