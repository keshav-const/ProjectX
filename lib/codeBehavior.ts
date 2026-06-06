import type { CommitDetail } from "@/lib/github";
import { detectLanguage } from "@/lib/languages";

// Deterministic per-commit code-content metrics. LLMs are bad at counting; we
// compute every number from raw patch text, then the AI interprets.

export interface CodeWritingMetrics {
  sampledCommits: number;
  avgLinesAdded: number;
  avgLinesDeleted: number;
  avgFilesPerCommit: number;
  addToDeleteRatio: number; // additions / max(1, deletions)
  largestCommitLines: number;
  // Whitespace-only or near-trivial commits (≤2 net lines). Sign of churn /
  // formatting commits not bundled with substantive change.
  trivialCommitRatio: number;
  // Lines that look like comments / docstrings in added patches.
  commentLineRatio: number;
  // Lines that contain TODO / FIXME / HACK / XXX in added patches.
  todoMarkerCount: number;
  // Average added-line length (chars). Long lines = dense / less readable.
  avgAddedLineLength: number;
  // Files-touched-per-commit distribution: "narrow" (≤2 files) vs "wide" (>5).
  narrowCommitRatio: number;
  wideCommitRatio: number;
  // Top languages this contributor edits.
  topLanguages: { language: string; lines: number }[];
}

const COMMENT_RE = /^(\/\/|#|\/\*|\*|<!--|--)/;
const TODO_RE = /\b(TODO|FIXME|HACK|XXX|BUG)\b/i;

interface AddedLineAccumulator {
  count: number;
  totalLen: number;
  commentCount: number;
  todoCount: number;
}

function parsePatch(patch: string | undefined): {
  addedLines: string[];
  removedLines: string[];
} {
  if (!patch) return { addedLines: [], removedLines: [] };
  const addedLines: string[] = [];
  const removedLines: string[] = [];
  for (const line of patch.split("\n")) {
    if (line.startsWith("+++") || line.startsWith("---")) continue;
    if (line.startsWith("@@")) continue;
    if (line.startsWith("+")) addedLines.push(line.slice(1));
    else if (line.startsWith("-")) removedLines.push(line.slice(1));
  }
  return { addedLines, removedLines };
}

export function computeCodeWritingMetrics(
  commits: CommitDetail[],
): CodeWritingMetrics {
  if (commits.length === 0) {
    return emptyMetrics();
  }

  let totalAdded = 0;
  let totalDeleted = 0;
  let totalFilesTouched = 0;
  let largest = 0;
  let trivial = 0;
  let narrow = 0;
  let wide = 0;

  const added: AddedLineAccumulator = {
    count: 0,
    totalLen: 0,
    commentCount: 0,
    todoCount: 0,
  };

  const langLines = new Map<string, number>();

  for (const c of commits) {
    totalAdded += c.stats.additions;
    totalDeleted += c.stats.deletions;
    totalFilesTouched += c.files.length;
    largest = Math.max(largest, c.stats.total);
    if (c.stats.total <= 2) trivial++;
    if (c.files.length <= 2) narrow++;
    else if (c.files.length > 5) wide++;

    for (const f of c.files) {
      const lang = detectLanguage(f.filename);
      if (lang !== "Unknown") {
        langLines.set(lang, (langLines.get(lang) ?? 0) + f.additions);
      }
      const { addedLines } = parsePatch(f.patch);
      for (const line of addedLines) {
        const trimmed = line.trimStart();
        if (trimmed === "") continue;
        added.count++;
        added.totalLen += line.length;
        if (COMMENT_RE.test(trimmed)) added.commentCount++;
        if (TODO_RE.test(line)) added.todoCount++;
      }
    }
  }

  const n = commits.length;
  const topLanguages = [...langLines.entries()]
    .sort((a, b) => b[1] - a[1])
    .slice(0, 5)
    .map(([language, lines]) => ({ language, lines }));

  return {
    sampledCommits: n,
    avgLinesAdded: Math.round(totalAdded / n),
    avgLinesDeleted: Math.round(totalDeleted / n),
    avgFilesPerCommit: Math.round((totalFilesTouched / n) * 10) / 10,
    addToDeleteRatio:
      Math.round((totalAdded / Math.max(1, totalDeleted)) * 100) / 100,
    largestCommitLines: largest,
    trivialCommitRatio: trivial / n,
    commentLineRatio:
      added.count === 0 ? 0 : added.commentCount / added.count,
    todoMarkerCount: added.todoCount,
    avgAddedLineLength:
      added.count === 0 ? 0 : Math.round(added.totalLen / added.count),
    narrowCommitRatio: narrow / n,
    wideCommitRatio: wide / n,
    topLanguages,
  };
}

function emptyMetrics(): CodeWritingMetrics {
  return {
    sampledCommits: 0,
    avgLinesAdded: 0,
    avgLinesDeleted: 0,
    avgFilesPerCommit: 0,
    addToDeleteRatio: 0,
    largestCommitLines: 0,
    trivialCommitRatio: 0,
    commentLineRatio: 0,
    todoMarkerCount: 0,
    avgAddedLineLength: 0,
    narrowCommitRatio: 0,
    wideCommitRatio: 0,
    topLanguages: [],
  };
}
