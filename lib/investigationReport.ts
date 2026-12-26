/** Validate local report shape and consistency; this does not authenticate evidence. */
export type ObservationStatus = "pass" | "assertion_failed" | "error" | "timeout";
export type Verdict = "reproduced" | "not_reproduced" | "inconclusive";
export interface Observation {
  role: "known_good" | "suspect";
  commit: string;
  attempt: number;
  status: ObservationStatus;
  duration_ms: number;
  failure_signature: string | null;
  detail: string;
  stdout: string;
  stderr: string;
  runtime_version?: string | null;
}
export interface SnapshotManifest {
  archive_sha256: string;
  archive_bytes: number;
  file_count: number;
  file_bytes: number;
  dependency_files: { path: string; sha256: string }[];
  dependency_bundle?: {
    policy: "npm-lock-v3-flat-offline-v1";
    archive_sha256: string;
    archive_bytes: number;
    file_count: number;
    lock_sha256: string;
    packages: { name: string; version: string; sha512: string }[];
  };
}
export interface InvestigationReport {
  schema_version: "1.0" | "1.1";
  runner_version: string;
  runtime?: { name: "python-unittest" | "node-typescript"; version: string };
  input_manifests?: { known_good: SnapshotManifest; suspect: SnapshotManifest };
  execution_mode: "trusted_local_subprocess" | "experimental_docker_runsc";
  sandbox?: {
    profile: "docker-runsc-offline-python-v1" | "docker-runsc-offline-node-v1";
    image_id: string;
    runtime: "runsc";
    network: "none";
    memory_mib: 512;
    cpus: 1;
    pids: 64;
    work_tmpfs_mib: 160;
    tmp_tmpfs_mib: 16;
    shm_mib: 8;
    validation: "experimental_unverified";
  };
  generated_at: string;
  known_good_commit: string;
  suspect_commit: string;
  witness: { name: string; sha256: string; test_id: string };
  repeats: number;
  timeout_seconds: number;
  verdict: Verdict;
  observations: Observation[];
  environment: { python: string; platform: string; machine: string };
  limitations: string[];
}

const SHA = /^[a-f0-9]{40}(?:[a-f0-9]{24})?$/;
const DIGEST = /^[a-f0-9]{64}$/;
function object(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}
function str(value: unknown, max = 500): value is string {
  return typeof value === "string" && value.length <= max;
}
function int(value: unknown, min: number, max: number): value is number {
  return typeof value === "number" && Number.isSafeInteger(value) && value >= min && value <= max;
}
function matches(value: unknown, pattern: RegExp): value is string {
  return typeof value === "string" && pattern.test(value);
}

function validBundle(value: unknown, lockFiles: unknown[]): boolean {
  return object(value) && value.policy === "npm-lock-v3-flat-offline-v1" &&
    matches(value.archive_sha256, DIGEST) && int(value.archive_bytes, 1, 8 * 1024 * 1024) &&
    int(value.file_count, 1, 2000) && matches(value.lock_sha256, DIGEST) &&
    lockFiles.some(file => object(file) && file.path === "package-lock.json" && file.sha256 === value.lock_sha256) &&
    Array.isArray(value.packages) && value.packages.length > 0 && value.packages.length <= 32 &&
    value.packages.every(pkg => object(pkg) && str(pkg.name, 255) &&
      matches(pkg.name, /^(?:@[a-z0-9][a-z0-9._-]*\/)?[a-z0-9][a-z0-9._-]*$/) &&
      str(pkg.version, 128) && matches(pkg.version, /^\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.-]+)?$/) &&
      matches(pkg.sha512, /^[a-f0-9]{128}$/)) &&
    new Set(value.packages.map(pkg => pkg.name)).size === value.packages.length;
}

function validManifest(value: unknown): value is SnapshotManifest {
  return object(value) && matches(value.archive_sha256, DIGEST) &&
    int(value.archive_bytes, 1, 64 * 1024 * 1024) && int(value.file_count, 0, 10000) &&
    int(value.file_bytes, 0, 64 * 1024 * 1024) && value.file_bytes <= value.archive_bytes &&
    Array.isArray(value.dependency_files) && value.dependency_files.length <= 32 &&
    value.dependency_files.every((item) => object(item) && matches(item.path, /^[A-Za-z0-9_.-]{1,255}$/) &&
      matches(item.sha256, DIGEST)) && new Set(value.dependency_files.map((item) => item.path)).size === value.dependency_files.length &&
    (value.dependency_bundle === undefined || validBundle(value.dependency_bundle, value.dependency_files));
}
function validRuntimeAndInputs(input: Record<string, unknown>): boolean {
  const pythonId = /^[A-Za-z_][A-Za-z0-9_]*\.test_[A-Za-z0-9_]+$/;
  if (!object(input.witness)) return false;
  if (input.schema_version === "1.0") return matches(input.witness.test_id, pythonId);
  const runtime = input.runtime;
  return object(runtime) && str(runtime.version, 100) && runtime.version.length > 0 &&
    ((runtime.name === "python-unittest" && matches(input.witness.test_id, pythonId)) ||
      (runtime.name === "node-typescript" && matches(input.witness.test_id, /^test_[A-Za-z0-9_]+$/))) &&
    object(input.input_manifests) && validManifest(input.input_manifests.known_good) &&
    validManifest(input.input_manifests.suspect);
}

function validExecutionMode(input: Record<string, unknown>): boolean {
  // Offline dependency evidence belongs only to the selected Node candidate.
  if (object(input.input_manifests)) {
    const hasBundle = [input.input_manifests.known_good, input.input_manifests.suspect]
      .some(value => object(value) && value.dependency_bundle !== undefined);
    if (hasBundle && (input.execution_mode !== "experimental_docker_runsc" ||
        !object(input.runtime) || input.runtime.name !== "node-typescript")) return false;
  }
  if (input.execution_mode === "trusted_local_subprocess") return true;
  if (input.schema_version !== "1.1" || input.execution_mode !== "experimental_docker_runsc" ||
      !object(input.sandbox) || !object(input.runtime)) return false;
  const sandbox = input.sandbox;
  const profile = input.runtime.name === "python-unittest" ? "docker-runsc-offline-python-v1" :
    input.runtime.name === "node-typescript" ? "docker-runsc-offline-node-v1" : null;
  return profile !== null && sandbox.profile === profile && matches(sandbox.image_id, /^sha256:[a-f0-9]{64}$/) &&
    sandbox.runtime === "runsc" && sandbox.network === "none" && sandbox.validation === "experimental_unverified" &&
    sandbox.memory_mib === 512 && sandbox.cpus === 1 && sandbox.pids === 64 &&
    sandbox.work_tmpfs_mib === 160 && sandbox.tmp_tmpfs_mib === 16 && sandbox.shm_mib === 8;
}

export function classifyReport(observations: Observation[], repeats: number): Verdict {
  const good = observations.filter((o) => o.role === "known_good");
  const suspect = observations.filter((o) => o.role === "suspect");
  if (good.length !== repeats || suspect.length !== repeats || good.some((o) => o.status !== "pass")) return "inconclusive";
  if (suspect.every((o) => o.status === "pass")) return "not_reproduced";
  const signatures = new Set(suspect.map((o) => o.failure_signature));
  return suspect.every((o) => o.status === "assertion_failed") && signatures.size === 1 && !signatures.has(null)
    ? "reproduced" : "inconclusive";
}

export function parseInvestigationReport(input: unknown): InvestigationReport {
  if (!object(input) || (input.schema_version !== "1.0" && input.schema_version !== "1.1") ||
      !validExecutionMode(input) || !str(input.runner_version) ||
      !str(input.generated_at) || !Number.isFinite(Date.parse(input.generated_at)) ||
      !matches(input.known_good_commit, SHA) || !matches(input.suspect_commit, SHA) ||
      input.known_good_commit === input.suspect_commit || !int(input.repeats, 2, 5) ||
      typeof input.timeout_seconds !== "number" || !Number.isFinite(input.timeout_seconds) ||
      input.timeout_seconds < 0.1 || input.timeout_seconds > 120 ||
      !object(input.witness) || !str(input.witness.name) || !matches(input.witness.sha256, DIGEST) ||
      !validRuntimeAndInputs(input) ||
      !object(input.environment) || !str(input.environment.python) ||
      !str(input.environment.platform) || !str(input.environment.machine) ||
      !Array.isArray(input.limitations) || input.limitations.length > 10 ||
      !input.limitations.every((item) => str(item, 1000)) || !Array.isArray(input.observations) ||
      input.observations.length !== 2 * input.repeats) {
    throw new Error("Unsupported or malformed ProjectX report.");
  }
  const seen = new Set<string>();
  for (const observation of input.observations) {
    if (!object(observation) || (observation.role !== "known_good" && observation.role !== "suspect") ||
        !int(observation.attempt, 1, input.repeats) ||
        observation.commit !== (observation.role === "known_good" ? input.known_good_commit : input.suspect_commit) ||
        (observation.status !== "pass" && observation.status !== "assertion_failed" && observation.status !== "error" && observation.status !== "timeout") ||
        !int(observation.duration_ms, 0, Number.MAX_SAFE_INTEGER) ||
        (observation.status === "assertion_failed" ? !matches(observation.failure_signature, DIGEST) : observation.failure_signature !== null) ||
        !str(observation.detail, 24000) || !str(observation.stdout, 24000) || !str(observation.stderr, 24000)) {
      throw new Error("Malformed observation in report.");
    }
    if (input.execution_mode === "experimental_docker_runsc" &&
        ((observation.status === "pass" || observation.status === "assertion_failed") &&
          (!object(input.runtime) || !matches(observation.runtime_version, input.runtime.name === "node-typescript" ? /^v\d+\.\d+\.\d+$/ : /^3\.\d+\.\d+$/) ||
            observation.runtime_version !== input.runtime.version))) {
      throw new Error("Candidate observation has inconsistent runtime evidence.");
    }
    const key = `${observation.role}:${observation.attempt}`;
    if (seen.has(key)) throw new Error("Duplicate observation in report.");
    seen.add(key);
  }
  const report = input as unknown as InvestigationReport;
  if (report.verdict !== classifyReport(report.observations, report.repeats)) {
    throw new Error("Reported verdict is inconsistent with the observations.");
  }
  if (report.schema_version === "1.0") {
    const { runtime: _legacyRuntime, input_manifests: _legacyInputs, sandbox: _legacySandbox, ...legacy } = report;
    // Phase 1 had no typed runtime/manifest contract; don't display unvalidated additions.
    void _legacyRuntime;
    void _legacyInputs;
    void _legacySandbox;
    return legacy;
  }
  if (report.execution_mode === "trusted_local_subprocess") {
    const { sandbox: _unusedSandbox, ...local } = report;
    void _unusedSandbox;
    return local;
  }
  return report;
}
