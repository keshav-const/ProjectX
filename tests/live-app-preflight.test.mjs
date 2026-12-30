import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { spawnSync } from "node:child_process";

const workflow = readFileSync(new URL("../.github/workflows/phase3-live-github-app.yml", import.meta.url), "utf8");
const scriptFor = (name) => {
  const step = workflow.split(`      - name: ${name}\n`)[1]?.split("\n      - name: ")[0];
  assert.ok(step, "Expected workflow step");
  const script = step.split("        run: |\n")[1];
  assert.ok(script, "Expected Bash run body");
  return script.trimEnd().split("\n").map((line) => line.slice(10)).join("\n");
};
const run = (script, env) => spawnSync("bash", ["-s"], {
  input: script,
  encoding: "utf8",
  env: { PATH: process.env.PATH, ...env },
});
const bashOnly = { skip: process.platform === "win32" };

test("live App preflight identifies missing IDs without disclosing values", bashOnly, () => {
  const script = scriptFor("Validate owner-provisioned identifiers before dependencies");
  const cases = [
    ["", "123", "PROJECTX_GITHUB_APP_ID"],
    ["42", "", "PROJECTX_INSTALLATION_ID"],
    ["invalid-sensitive-placeholder", "123", "PROJECTX_GITHUB_APP_ID"],
  ];
  for (const [app, installation, missing] of cases) {
    const result = run(script, { PROJECTX_GITHUB_APP_ID: app, PROJECTX_INSTALLATION_ID: installation });
    assert.equal(result.status, 1);
    assert.match(result.stdout, new RegExp(missing));
    assert.doesNotMatch(result.stdout + result.stderr, /invalid-sensitive-placeholder/);
  }
  const valid = run(script, { PROJECTX_GITHUB_APP_ID: "42", PROJECTX_INSTALLATION_ID: "123" });
  assert.equal(valid.status, 0);
  assert.equal(valid.stdout + valid.stderr, "");
});

test("live App final step diagnoses missing PEM without loading credentials", bashOnly, () => {
  const script = scriptFor("Verify owner-provisioned App and read-only static acquisition");
  const result = run(script, {
    PROJECTX_APP_PEM: "",
    PROJECTX_GITHUB_APP_ID: "42",
    PROJECTX_INSTALLATION_ID: "123",
  });
  assert.equal(result.status, 1);
  assert.match(result.stdout, /Set PROJECTX_GITHUB_APP_PEM/);
});
