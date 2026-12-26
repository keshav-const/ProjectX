import assert from "node:assert/strict";
import { test } from "node:test";
import { parseInvestigationReport } from "../lib/investigationReport.ts";

function report() {
  const good = "a".repeat(40);
  const suspect = "b".repeat(40);
  const signature = "f".repeat(64);
  return {
    schema_version: "1.0", runner_version: "0.1.0",
    execution_mode: "trusted_local_subprocess", generated_at: "2026-12-26T00:00:00Z",
    known_good_commit: good, suspect_commit: suspect, repeats: 2, timeout_seconds: 15,
    witness: { name: "witness.py", sha256: "c".repeat(64), test_id: "ExampleTest.test_bug" },
    environment: { python: "3.12", platform: "Linux", machine: "x86_64" },
    limitations: [], verdict: "reproduced",
    observations: [1, 2].flatMap((attempt) => [
      { role: "known_good", commit: good, attempt, status: "pass", failure_signature: null, duration_ms: 10, detail: "", stdout: "", stderr: "" },
      { role: "suspect", commit: suspect, attempt, status: "assertion_failed", failure_signature: signature, duration_ms: 10, detail: "AssertionError", stdout: "", stderr: "" },
    ]),
  };
}
test("accepts consistent differential evidence", () => assert.equal(parseInvestigationReport(report()).verdict, "reproduced"));
test("rejects a claimed reproduction backed only by timeouts", () => {
  const value = report();
  Object.assign(value.observations[1], { status: "timeout", failure_signature: null });
  assert.throws(() => parseInvestigationReport(value), /inconsistent/);
});
test("rejects duplicate attempts and mismatched commits", () => {
  let value = report();
  value.observations[3] = value.observations[1];
  assert.throws(() => parseInvestigationReport(value), /Duplicate/);
  value = report();
  value.observations[1].commit = value.known_good_commit;
  assert.throws(() => parseInvestigationReport(value), /Malformed observation/);
});
test("rejects malformed input", () => assert.throws(() => parseInvestigationReport({}), /malformed/));
