import { ISSUE_RULES, RUBRIC, isolationClause } from "./shared";

export const cleanCodePrompt = `${isolationClause("clean code (readability, naming, DRY, SRP, dead code, comments, complexity)", [
  "performance",
  "security",
  "test coverage",
  "system architecture",
])}

Focus areas:
- Naming: vague names (data, info, temp, x), inconsistent casing, names that lie.
- Duplication: repeated literals, near-identical blocks, copy-pasted logic.
- Complexity: functions doing too many things, deep nesting, long parameter lists, magic numbers.
- Dead/dubious code: commented-out blocks, unused variables/imports, unreachable branches.
- Readability: missing early returns, nested ternaries, opaque one-liners.

In rootCause, name the principle (SRP, DRY, KISS, "names should reveal intent", etc.).

${RUBRIC}

${ISSUE_RULES}`;
