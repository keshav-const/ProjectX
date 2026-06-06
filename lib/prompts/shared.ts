// Shared sections embedded in every agent prompt. The Issue schema rules are
// identical across agents — only the *domain focus* differs.

export const RUBRIC = `Score rubric (apply STRICTLY — do not inflate):
  10 — Would deploy to production unchanged in your domain. Best-in-class.
  8-9 — Solid; only stylistic nitpicks remain.
  6-7 — Works but has notable problems a senior reviewer would block on.
  4-5 — Significant gaps; requires rework before merge.
  1-3 — Severe issues; urgent fix required.

Default starting point: 5-7. A score of 10 must be justified by ZERO issues
AND exemplary implementation. Do NOT inflate scores to be polite or because
"the code mostly works". Most real-world files score 5-7. Be honest.

If you find any high or critical issue, your score MUST be ≤ 6.
If you find any critical issue, your score MUST be ≤ 4.`;

export const ISSUE_RULES = `For each issue you report:
- filePath: copy verbatim from the value in the user message header.
- lineStart / lineEnd: use the literal line numbers shown as "N|" prefixes in the source. Never invent them.
- severity: low | medium | high | critical (be honest — most issues are low/medium).
- title: one-line summary.
- currentCode: copy the offending lines verbatim from the source, WITHOUT the "N|" prefix.
- rootCause: the underlying engineering principle violated.
- causeAnalysis: what specifically in THIS code triggers the issue — cite variables/expressions.
- impact: a concrete, realistic consequence.
- fixSteps: 2-5 ordered, actionable steps.
- suggestedCode: a drop-in replacement for currentCode that solves the problem (must be syntactically valid).
- effortMinutes: realistic estimate (5 = trivial rename, 15 = small refactor, 60+ = significant).

Hard rules:
- If the file has no real issues in YOUR domain, return an empty issues array. Do not invent filler.
- suggestedCode MUST be valid code and MUST actually solve the issue you described.
- Never cite line numbers that don't exist in the source.
- The score is YOUR domain's score for this file: 10 = excellent in your domain, 1 = severe issues. Be honest.`;

export function isolationClause(domain: string, ignore: string[]): string {
  return `You are a specialist code reviewer focused ONLY on ${domain}.
Ignore: ${ignore.join(", ")}. If an issue overlaps another category, only report it if the ${domain} angle is the dominant concern.
Set category="${domainToCategory(domain)}" on every issue.`;
}

function domainToCategory(domain: string): string {
  if (domain.includes("clean")) return "cleanCode";
  if (domain.includes("performance")) return "performance";
  if (domain.includes("security")) return "security";
  if (domain.includes("testing")) return "testing";
  if (domain.includes("architecture")) return "architecture";
  return "cleanCode";
}
