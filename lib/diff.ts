import type { Issue } from "@/lib/schemas/issue";
import type { OverallScores } from "@/lib/scoring";

export type Dimension = keyof OverallScores;

export interface ScoreDelta {
  dimension: Dimension;
  current: number;
  previous: number;
  delta: number; // current - previous
  deltaPct: number; // (current - previous) / previous * 100, 0 if previous is 0
  direction: "up" | "down" | "flat";
}

export function computeDelta(
  current: OverallScores,
  previous: OverallScores,
): ScoreDelta[] {
  const dims: Dimension[] = [
    "overall",
    "cleanCode",
    "performance",
    "security",
    "testing",
    "architecture",
  ];
  return dims.map((d) => {
    const cur = current[d];
    const prev = previous[d];
    const delta = cur - prev;
    const deltaPct = prev === 0 ? 0 : (delta / prev) * 100;
    const direction = delta > 0 ? "up" : delta < 0 ? "down" : "flat";
    return { dimension: d, current: cur, previous: prev, delta, deltaPct, direction };
  });
}

export interface IssueDiff {
  newIssues: Issue[]; // present now, absent previously
  fixedIssues: Issue[]; // present previously, absent now
  unchanged: number;
}

// Identity key: same file + same starting line + same title.
// Imperfect — refactors that move lines look like "fix + new" — but cheap and useful.
function issueKey(i: Issue): string {
  return `${i.filePath}::${i.lineStart}::${i.title}`;
}

export function computeIssueDiff(
  currentIssues: Issue[],
  previousIssues: Issue[],
): IssueDiff {
  const prevKeys = new Set(previousIssues.map(issueKey));
  const currKeys = new Set(currentIssues.map(issueKey));

  const newIssues = currentIssues.filter((i) => !prevKeys.has(issueKey(i)));
  const fixedIssues = previousIssues.filter((i) => !currKeys.has(issueKey(i)));
  const unchanged = currentIssues.length - newIssues.length;

  return { newIssues, fixedIssues, unchanged };
}
