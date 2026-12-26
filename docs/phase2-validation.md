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
