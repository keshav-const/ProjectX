import type { CommitMeta } from "@/lib/github";

// Deterministic metrics computed purely in TS. LLMs are bad at counting; we
// compute every number here and only ask the AI to *interpret* them. This is the
// hybrid pattern that makes the standout feature actually trustworthy.

export interface BehaviorMetrics {
  totalCommits: number;
  dateRange: { firstCommit: string; lastCommit: string } | null;
  spanDays: number;
  commitsPerWeek: number;
  // Message-type breakdown (conventional-commit-ish heuristics).
  byMessageType: {
    fix: number;
    feature: number;
    refactor: number;
    chore: number;
    docs: number;
    test: number;
    style: number;
    perf: number;
    other: number;
  };
  fixRatio: number; // 0..1
  // Time of day (UTC). Hours 0-23.
  byHour: number[];
  nightOwlRatio: number; // % of commits between 22:00-04:59 UTC
  // Day of week (0=Sun..6=Sat, UTC).
  byDayOfWeek: number[];
  weekendRatio: number; // % on Sat/Sun
  // Contributors.
  uniqueAuthors: number;
  topAuthors: { name: string; count: number }[];
  // Gaps between consecutive commits (seconds).
  medianGapSec: number;
  longestGapSec: number;
  // "Burst" commits = within 5 min of previous. Sign of incremental WIP.
  burstRatio: number;
  // Average message length (characters). Short = "fix" / "wip"; long = descriptive.
  avgMessageLen: number;
  // Single-word / placeholder commits ("wip", "update", "asdf").
  lowEffortMessageRatio: number;
}

const FIX_RE = /^(fix|bug|hotfix|patch|resolve|close)\b/i;
const FEAT_RE = /^(feat|add|new|implement|introduce)\b/i;
const REFACTOR_RE = /^(refactor|cleanup|rename|move|reorganize|extract)\b/i;
const CHORE_RE = /^(chore|build|deps|dep|bump|release|version)\b/i;
const DOCS_RE = /^(docs?|readme|comment)\b/i;
const TEST_RE = /^(test|spec)\b/i;
const STYLE_RE = /^(style|format|lint|prettier)\b/i;
const PERF_RE = /^(perf|optim|speed|cache)\b/i;
const LOW_EFFORT_RE =
  /^(wip|update|updates|change|changes|edit|edits|asdf|fix|tmp|temp|test|.{1,3})$/i;

function classify(msg: string): keyof BehaviorMetrics["byMessageType"] {
  const first = msg.split("\n")[0].trim();
  if (FIX_RE.test(first)) return "fix";
  if (FEAT_RE.test(first)) return "feature";
  if (REFACTOR_RE.test(first)) return "refactor";
  if (CHORE_RE.test(first)) return "chore";
  if (DOCS_RE.test(first)) return "docs";
  if (TEST_RE.test(first)) return "test";
  if (STYLE_RE.test(first)) return "style";
  if (PERF_RE.test(first)) return "perf";
  return "other";
}

function median(nums: number[]): number {
  if (nums.length === 0) return 0;
  const sorted = [...nums].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 === 0
    ? Math.round((sorted[mid - 1] + sorted[mid]) / 2)
    : sorted[mid];
}

export function computeBehaviorMetrics(commits: CommitMeta[]): BehaviorMetrics {
  const totalCommits = commits.length;
  const byMessageType = {
    fix: 0,
    feature: 0,
    refactor: 0,
    chore: 0,
    docs: 0,
    test: 0,
    style: 0,
    perf: 0,
    other: 0,
  };
  const byHour = new Array(24).fill(0);
  const byDayOfWeek = new Array(7).fill(0);
  const authorCounts = new Map<string, number>();
  const dates: number[] = [];
  let lowEffort = 0;
  let totalLen = 0;
  let nightOwl = 0;
  let weekend = 0;

  for (const c of commits) {
    const type = classify(c.message);
    byMessageType[type]++;
    const firstLine = c.message.split("\n")[0].trim();
    totalLen += firstLine.length;
    if (LOW_EFFORT_RE.test(firstLine)) lowEffort++;

    const d = new Date(c.authorDate);
    // Shift UTC → IST (UTC+5:30). User-facing chart axes label IST.
    const istMs = d.getTime() + 5.5 * 3600 * 1000;
    const ist = new Date(istMs);
    const h = ist.getUTCHours();
    byHour[h]++;
    if (h >= 22 || h < 5) nightOwl++;
    const dow = ist.getUTCDay();
    byDayOfWeek[dow]++;
    if (dow === 0 || dow === 6) weekend++;
    dates.push(d.getTime());

    const author = c.authorName ?? c.authorLogin ?? "unknown";
    authorCounts.set(author, (authorCounts.get(author) ?? 0) + 1);
  }

  // Commits come newest-first from GH API; sort ascending for gap calc.
  dates.sort((a, b) => a - b);
  const gaps: number[] = [];
  for (let i = 1; i < dates.length; i++) {
    gaps.push((dates[i] - dates[i - 1]) / 1000);
  }
  const medianGapSec = median(gaps);
  const longestGapSec = gaps.length ? Math.max(...gaps) : 0;
  const burstRatio =
    gaps.length === 0 ? 0 : gaps.filter((g) => g < 300).length / gaps.length;

  const firstCommitTs = dates[0];
  const lastCommitTs = dates[dates.length - 1];
  const spanDays =
    dates.length >= 2 ? (lastCommitTs - firstCommitTs) / (86_400_000) : 0;
  const commitsPerWeek = spanDays > 0 ? (totalCommits / spanDays) * 7 : 0;

  const topAuthors = [...authorCounts.entries()]
    .sort((a, b) => b[1] - a[1])
    .slice(0, 5)
    .map(([name, count]) => ({ name, count }));

  return {
    totalCommits,
    dateRange:
      dates.length === 0
        ? null
        : {
            firstCommit: new Date(firstCommitTs).toISOString(),
            lastCommit: new Date(lastCommitTs).toISOString(),
          },
    spanDays: Math.round(spanDays * 10) / 10,
    commitsPerWeek: Math.round(commitsPerWeek * 10) / 10,
    byMessageType,
    fixRatio: totalCommits ? byMessageType.fix / totalCommits : 0,
    byHour,
    nightOwlRatio: totalCommits ? nightOwl / totalCommits : 0,
    byDayOfWeek,
    weekendRatio: totalCommits ? weekend / totalCommits : 0,
    uniqueAuthors: authorCounts.size,
    topAuthors,
    medianGapSec,
    longestGapSec,
    burstRatio,
    avgMessageLen: totalCommits ? Math.round(totalLen / totalCommits) : 0,
    lowEffortMessageRatio: totalCommits ? lowEffort / totalCommits : 0,
  };
}
