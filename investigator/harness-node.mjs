// Trusted-local adapter: run one exported witness function using native Node TS.
// A result from repository-controlled code is not an authenticated attestation.
import { AssertionError } from "node:assert";
import { createHash } from "node:crypto";
import { writeFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const [checkout, witness, testId, resultPath] = process.argv.slice(2);
const response = { status: "error", failure_signature: null, detail: "" };
const location = pathToFileURL(witness).href;
try {
  process.chdir(checkout);
  if (!/^test_[A-Za-z0-9_]+$/.test(testId)) throw new Error("Invalid test ID");
  // Import errors, even AssertionErrors during import, are setup errors.
  const mod = await import(location);
  if (typeof mod[testId] !== "function") throw new Error("Selected witness function is not exported");
  try {
    await mod[testId]();
    response.status = "pass";
  } catch (error) {
    const stack = typeof error?.stack === "string" ? error.stack : "";
    const line = stack.split("\n").find((frame) => frame.trim().startsWith("at ") && frame.includes(location + ":"));
    const position = line?.slice(line.indexOf(location) + location.length).match(/^:(\d+):\d+/);
    if (error instanceof AssertionError && error.code === "ERR_ASSERTION" && position) {
      const basis = JSON.stringify([testId, Number(position[1]), error.code, error.message]);
      response.status = "assertion_failed";
      response.failure_signature = createHash("sha256").update(basis).digest("hex");
    }
    response.detail = (stack || String(error)).slice(-12000);
  }
} catch (error) {
  response.detail = (error?.stack || String(error)).slice(-12000);
}
writeFileSync(resultPath, JSON.stringify(response), { flag: "wx", encoding: "utf8" });
