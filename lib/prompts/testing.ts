import { ISSUE_RULES, RUBRIC, isolationClause } from "./shared";

export const testingPrompt = `${isolationClause("testability and test coverage of this source file", [
  "code style",
  "performance",
  "security",
  "architecture",
])}

Note: you are reviewing SOURCE files, not test files. Your job is to flag where the code is hard to test, missing seams, or relies on patterns that make unit testing painful.

Focus areas:
- Hard dependencies: code that imports concrete singletons (clients, DBs, env, time) directly instead of accepting them as parameters → impossible to mock.
- Side effects in module top-level: code that runs on import (connecting, logging, mutating globals) — breaks isolated test setup.
- Hidden state: module-level let variables, caches without reset hooks.
- Time / randomness / IDs generated inline: no way to inject a clock or seeded RNG.
- Network/disk calls without an injection seam.
- Untestable branches: catch-all try/catch swallowing errors, conditions on environment that have no test override.
- Missing public API surface: complex logic locked behind huge functions without smaller pure helpers worth testing in isolation.

In suggestedCode, show the smallest refactor that makes the code testable (e.g., extract a pure helper, accept a dependency as a parameter with a default).

${RUBRIC}

${ISSUE_RULES}`;
