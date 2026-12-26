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

function v11() {
  const value = report();
  const manifest = { archive_sha256: "d".repeat(64), archive_bytes: 10240, file_count: 1, file_bytes: 10, dependency_files: [] };
  return {
    ...value, schema_version: "1.1", runtime: { name: "node-typescript", version: "v24.24.0" },
    witness: { ...value.witness, name: "witness.mts", test_id: "test_duplicate" },
    input_manifests: { known_good: manifest, suspect: { ...manifest, archive_sha256: "e".repeat(64) } },
  };
}
test("accepts v1.1 runtime and immutable input manifests", () => {
  assert.equal(parseInvestigationReport(v11()).runtime.name, "node-typescript");
});
test("rejects missing manifests or incompatible runtime/test ID", () => {
  const value = v11();
  value.input_manifests.known_good.archive_sha256 = "broken";
  assert.throws(() => parseInvestigationReport(value), /malformed/);
  const invalid = v11();
  invalid.runtime.name = "python-unittest";
  assert.throws(() => parseInvestigationReport(invalid), /malformed/);
});
test("legacy reports do not display unvalidated added runtime metadata", () => {
  const value = report();
  value.runtime = { name: "made-up", version: {} };
  assert.equal(parseInvestigationReport(value).runtime, undefined);
});

function candidate() {
  const value = v11();
  value.execution_mode = "experimental_docker_runsc";
  value.runtime = { name: "python-unittest", version: "3.12.16" };
  value.witness.test_id = "RegressionTest.test_duplicate";
  value.sandbox = {
    profile: "docker-runsc-offline-python-v1", image_id: "sha256:" + "a".repeat(64),
    runtime: "runsc", network: "none", memory_mib: 512, cpus: 1, pids: 64,
    work_tmpfs_mib: 160, tmp_tmpfs_mib: 16, shm_mib: 8,
    validation: "experimental_unverified",
  };
  value.observations = value.observations.map((observation) => ({ ...observation, runtime_version: "3.12.16" }));
  return value;
}
test("accepts only explicitly experimental candidate profile", () => {
  assert.equal(parseInvestigationReport(candidate()).sandbox.validation, "experimental_unverified");
  const value = candidate();
  value.sandbox.validation = "verified";
  assert.throws(() => parseInvestigationReport(value), /malformed/);
});
test("rejects a candidate with inconsistent guest runtime evidence", () => {
  const value = candidate();
  value.observations[1].runtime_version = "3.13.0";
  assert.throws(() => parseInvestigationReport(value), /inconsistent runtime/);
});

test("accepts Node candidate reports only with the matched Node profile and version", () => {
  const value = candidate();
  value.runtime = { name: "node-typescript", version: "v24.24.0" };
  value.witness.test_id = "test_duplicate";
  value.sandbox.profile = "docker-runsc-offline-node-v1";
  value.observations = value.observations.map(o => ({ ...o, runtime_version: "v24.24.0" }));
  assert.equal(parseInvestigationReport(value).runtime.name, "node-typescript");
  value.sandbox.profile = "docker-runsc-offline-python-v1";
  assert.throws(() => parseInvestigationReport(value), /malformed/);
});

test("validates offline bundle lock identity, package digests and candidate mode", () => {
  const value = candidate();
  value.runtime = { name: "node-typescript", version: "v24.24.0" };
  value.witness.test_id = "test_duplicate";
  value.sandbox.profile = "docker-runsc-offline-node-v1";
  value.observations = value.observations.map(o => ({ ...o, runtime_version: "v24.24.0" }));
  const manifest = value.input_manifests.known_good;
  manifest.dependency_files = [{path:"package-lock.json", sha256:"c".repeat(64)}];
  manifest.dependency_bundle = {policy:"npm-lock-v3-flat-offline-v1", archive_sha256:"d".repeat(64),
    archive_bytes:10240, file_count:2, lock_sha256:"c".repeat(64), packages:[{name:"fixture-math",version:"1.0.0",sha512:"e".repeat(128)}]};
  assert.equal(parseInvestigationReport(value).input_manifests.known_good.dependency_bundle.packages[0].name, "fixture-math");
  manifest.dependency_bundle.lock_sha256 = "a".repeat(64);
  assert.throws(() => parseInvestigationReport(value), /malformed/);
});
