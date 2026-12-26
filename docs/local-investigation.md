# Local investigation quickstart

Requirements: Linux or macOS, Git, Python 3.12+ (the standard library only), and Node.js 24.12+ for the web and TypeScript tests. Use only trusted local commits and a trusted Python or native TypeScript witness.

## Run the real demo

From the repository root:

```sh
python -m investigator.demo --output .projectx/demo.json
python -m json.tool .projectx/demo.json
npm ci
npm run dev
```

Open `http://localhost:3000/investigations` and import `.projectx/demo.json`. The demo builds a temporary synthetic repo with an idempotency regression, executes the same witness against each commit twice, and produces actual observations. The synthetic repo is deleted afterwards; rerun the demo with a fresh output filename. The original application needs its existing credentials for authenticated LLM review; the report viewer does not call model APIs or a database.

## Investigate your own trusted repo

Create a standalone `unittest` file outside the source checkout. Example (adapt the import/function to your project):

```python
import unittest
from payments import total

class PaymentTest(unittest.TestCase):
    def test_duplicate_payment(self):
        self.assertEqual(total([("id-1", 500), ("id-1", 500)]), 500)
```

```sh
mkdir -p .projectx
python -m investigator \
  --repo /path/to/trusted/repo \
  --known-good <base-ref> \
  --suspect <head-ref> \
  --witness /path/to/witness.py \
  --test-id PaymentTest.test_duplicate_payment \
  --output .projectx/investigation.json \
  --trust-local-code
```

The command resolves branch names once to commits and never modifies your checkout. The same witness is executed in fresh temporary copies. Repeats default to 2 (range 2–5), test timeout to 15 seconds (0.1–120); snapshots must be ≤64 MiB and ≤10,000 regular-file/directory archive entries; witnesses ≤256 KiB. Links and colliding names are rejected before any test runs. Reports include exact archive digests and hashes of recognized root dependency descriptors (not a dependency installation). Use a pure-Python/std-lib repo or one whose required dependencies are already available (no dependency installation, no virtualenv reconstruction). Each witness attempt is stopped after 256 KiB of combined stdout/stderr; retained excerpts are capped at 12,000 bytes per stream. Timeouts and output-limit stops are inconclusive. The engine accepts a cancellation callback for embedding; Ctrl-C stops the current process group. Detached descendants are not securely contained. A successful CLI exit means report saved, not necessarily a reproduced defect. Setup failures/invalid arguments exit nonzero. The report is not a forensic attestation and is never overwritten.

## Tests

```sh
npm test
npm run typecheck
python -m unittest discover -s investigator/tests -v
npm run lint
npm run build
```

The Node tests use native type stripping (Node 24.12+) without adding a test dependency. Python integration tests create isolated **temporary directories**, not security sandboxes, and execute only their own synthetic Git fixtures. No API keys/paid model calls are needed for these suites.

## Handling results

- A repeated suspect assertion + passing control is a demonstrated behavioral difference.
- A timeout, different assertion signature, import error, or failed known-good control is inconclusive, not proof.
- Both passing means the witness did not reproduce the reported defect.
- Do not share reports containing sensitive stdout, stderr, or source references without review. Always keep the original witness bytes and commit IDs to rerun.

**Never run arbitrary untrusted repositories or model-generated tests with this local engine.** It executes on your machine with the current user privileges; it is not a hosted sandbox. See [architecture](architecture-v2.md) and [decision log](../decision.md).

## Trusted TypeScript runtime (Phase 2)

Node 24.12+ can run erasable TypeScript natively; this adapter does not type-check or install packages. Create a standalone witness outside the repository. The engine copies it as `witness.mts` next to `checkout/`, so relative imports use the pinned tree:

```ts
import assert from "node:assert/strict";
import { total } from "./checkout/billing.mts";

export async function test_duplicate_item() {
  assert.equal(total([5, 5]), 5);
}
```

```sh
python -m investigator --repo /path/to/trusted/repo \
  --known-good <base-ref> --suspect <head-ref> \
  --runtime node-typescript --witness /path/to/witness.mts \
  --test-id test_duplicate_item --output .projectx/node-evidence.json \
  --trust-local-code
```

Exactly one exported function is called and awaited. Use `node:assert/strict`; top-level import/setup errors, missing functions, timeouts and other errors are inconclusive. No Jest/Vitest discovery, tsconfig aliases, transpilation, package installs or assertions in background tasks. Schema 1.1 records the runtime version and both manifests; the viewer still imports schema 1.0. The Node adapter runs on the host, so it is **trusted local only**.

## Experimental gVisor candidate (trusted fixtures only)

On a dedicated Linux worker with Docker/gVisor and an already provisioned trusted local Python 3.12+ image, add `--sandbox-image-id sha256:<64-hex-image-id>` to the Python investigation command. Keep `--trust-local-code`: this candidate is not approved for arbitrary or model-generated code. Do not pass a tag, registry URL, repository Dockerfile or credentials.

For example, after an operator provisions and verifies a volume-free image, record the local ID returned by `docker image inspect --format '{{.Id}}' <operator-approved-image>` and use it in the CLI. The runner never pulls images. It requires runsc and declared daemon resource capabilities, starts a disposable container per attempt, transfers the fixed input tar without host mounts, verifies cleanup, and aborts on provider or cleanup failure. No host fallback and no isolated Node adapter yet.

Reports show `experimental_docker_runsc`, profile, image ID and the actual guest Python version. The viewer displays the experimental label; this does not attest to live isolation. See [execution security](execution-security.md) and the release gates before running the candidate.

### Experimental isolated TypeScript

Use the same Node witness syntax as the trusted-local adapter, but add both `--runtime node-typescript` and `--sandbox-image-id sha256:<immutable-local-id>`. The operator-approved image needs `/usr/local/bin/python` (3.12+) and `/usr/local/bin/node` (24.12+). No installed Node is required on the controller. Runtime identity is recorded from the guest, not the controller.

```sh
python -m investigator.demo --runtime node-typescript \
  --sandbox-image-id "$PROJECTX_LIVE_SANDBOX_IMAGE_ID" \
  --output .projectx/candidate-node-demo.json
```

Candidate only, trusted synthetic fixtures exclusively until live worker validation. A missing/old guest runtime is an error and never executes on the host.

For isolated runs, `--sandbox-state-dir` optionally selects a persistent, private, shared-by-all-local-controllers worker state directory. See [durable single-worker recovery](execution-security.md#durable-single-worker-recovery) for quarantine diagnostics and the dry-run/apply reconciliation commands. It does not affect trusted local execution.
