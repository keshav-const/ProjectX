"use client";

import { use, useEffect, useMemo, useState } from "react";
import { GitCompareArrows } from "lucide-react";
import { ScoreCard } from "@/components/ScoreCard";
import { IssueCard } from "@/components/IssueCard";
import { CostPill } from "@/components/CostPill";
import { BackButton } from "@/components/BackButton";
import type { Issue, IssueCategory } from "@/lib/schemas/issue";

interface AnalysisDetail {
  id: string;
  createdAt: string;
  branch: string;
  analysisType: "full" | "diff";
  baseSha: string | null;
  headSha: string | null;
  baseLabel: string | null;
  headLabel: string | null;
  filesAnalyzed: { path: string; size: number }[];
  filesSkipped: { path: string; reason: string }[];
  scores: {
    overall: number;
    cleanCode: number;
    performance: number;
    security: number;
    testing: number;
    architecture: number;
  };
  issues: Issue[];
  tokenUsage: {
    prompt: number;
    completion: number;
    total: number;
    cachedPrompt: number;
  } | null;
  repo: {
    id: string;
    githubUrl: string;
    owner: string;
    repoName: string;
  } | null;
}

const SEVERITY_ORDER = { critical: 0, high: 1, medium: 2, low: 3 } as const;
const CATEGORY_FILTERS: { id: "all" | IssueCategory; label: string }[] = [
  { id: "all", label: "All" },
  { id: "security", label: "Security" },
  { id: "performance", label: "Performance" },
  { id: "cleanCode", label: "Clean Code" },
  { id: "architecture", label: "Architecture" },
  { id: "testing", label: "Testing" },
];

export default function AnalysisDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const [data, setData] = useState<AnalysisDetail | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState<"all" | IssueCategory>("all");

  useEffect(() => {
    fetch(`/api/analyses/${id}`)
      .then((r) => r.json())
      .then((d) => {
        if (d.error) setError(d.error);
        else setData(d);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Network error"))
      .finally(() => setLoading(false));
  }, [id]);

  const sortedIssues = useMemo(() => {
    if (!data) return [];
    const filtered =
      filter === "all"
        ? data.issues
        : data.issues.filter((i) => i.category === filter);
    return [...filtered].sort(
      (a, b) =>
        SEVERITY_ORDER[a.severity] - SEVERITY_ORDER[b.severity] ||
        a.filePath.localeCompare(b.filePath) ||
        a.lineStart - b.lineStart,
    );
  }, [data, filter]);

  const issueCountByCat = useMemo(() => {
    const counts: Record<string, number> = { all: 0 };
    if (data) {
      counts.all = data.issues.length;
      for (const issue of data.issues) {
        counts[issue.category] = (counts[issue.category] ?? 0) + 1;
      }
    }
    return counts;
  }, [data]);

  return (
    <main className="mx-auto w-full max-w-5xl flex flex-col gap-8 px-4 py-12">
      <header className="flex flex-col gap-2">
        {data?.repo && (
          <BackButton
            href={`/repos/${data.repo.id}`}
            label={`${data.repo.owner}/${data.repo.repoName}`}
          />
        )}
        <h1 className="text-2xl font-semibold tracking-tight text-fg flex items-center gap-2 flex-wrap">
          Analysis
          {data?.analysisType === "diff" && (
            <span className="inline-flex items-center gap-1 rounded-full bg-accent/15 text-accent px-2 py-0.5 text-xs font-medium">
              <GitCompareArrows className="h-3 w-3" />
              diff
            </span>
          )}
        </h1>
        {data && data.analysisType === "diff" && (
          <span className="text-xs text-fg-muted font-mono">
            {data.baseLabel} ({data.baseSha?.slice(0, 7)}) → {data.headLabel} (
            {data.headSha?.slice(0, 7)})
          </span>
        )}
        {data && (
          <span className="text-xs text-fg-subtle">
            {new Date(data.createdAt).toLocaleString()} ·{" "}
            {data.analysisType === "diff" ? "head ref " : "branch "}
            {data.branch} · {data.filesAnalyzed.length} file
            {data.filesAnalyzed.length === 1 ? "" : "s"}
          </span>
        )}
      </header>

      {loading && <p className="text-sm text-fg-muted">Loading…</p>}

      {error && (
        <div className="rounded-md border border-severity-crit/40 bg-severity-crit/5 p-3 text-sm text-severity-crit">
          <strong className="font-medium">Error:</strong> {error}
        </div>
      )}

      {data && (
        <>
          {data.tokenUsage && data.tokenUsage.total > 0 && (
            <CostPill usage={data.tokenUsage} />
          )}

          <section className="flex flex-col gap-3">
            <h2 className="text-xs font-medium uppercase tracking-wider text-fg-subtle">
              Scores
            </h2>
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
              <ScoreCard label="Overall" score={data.scores.overall} emphasis />
              <ScoreCard label="Clean Code" score={data.scores.cleanCode} />
              <ScoreCard label="Performance" score={data.scores.performance} />
              <ScoreCard label="Security" score={data.scores.security} />
              <ScoreCard label="Testing" score={data.scores.testing} />
              <ScoreCard label="Architecture" score={data.scores.architecture} />
            </div>
          </section>

          <section className="flex flex-col gap-3">
            <div className="flex items-center justify-between flex-wrap gap-3">
              <h2 className="text-xs font-medium uppercase tracking-wider text-fg-subtle">
                Issues ({data.issues.length})
              </h2>
              <div className="flex flex-wrap gap-1.5">
                {CATEGORY_FILTERS.map((c) => {
                  const count = issueCountByCat[c.id] ?? 0;
                  const active = filter === c.id;
                  return (
                    <button
                      key={c.id}
                      type="button"
                      onClick={() => setFilter(c.id)}
                      disabled={count === 0 && c.id !== "all"}
                      className={`rounded-md px-3 py-1 text-xs font-medium border transition-colors ${
                        active
                          ? "border-accent bg-accent text-accent-fg"
                          : "border-border bg-surface text-fg-muted hover:border-border-hover hover:text-fg disabled:opacity-40 disabled:cursor-not-allowed"
                      }`}
                    >
                      {c.label} ({count})
                    </button>
                  );
                })}
              </div>
            </div>

            {sortedIssues.length === 0 ? (
              <p className="text-sm text-fg-muted">No issues in this category.</p>
            ) : (
              <div className="flex flex-col gap-3">
                {sortedIssues.map((issue, i) => (
                  <IssueCard
                    key={`${issue.filePath}:${issue.lineStart}:${i}`}
                    issue={issue}
                    defaultOpen={i === 0}
                    githubBase={
                      data.repo
                        ? {
                            owner: data.repo.owner,
                            repo: data.repo.repoName,
                            branch: data.branch,
                          }
                        : undefined
                    }
                  />
                ))}
              </div>
            )}
          </section>

          {data.filesSkipped.length > 0 && (
            <section className="flex flex-col gap-2">
              <h2 className="text-xs font-medium uppercase tracking-wider text-fg-subtle">
                Skipped files ({data.filesSkipped.length})
              </h2>
              <ul className="text-xs text-fg-subtle space-y-1">
                {data.filesSkipped.map((s) => (
                  <li key={s.path} className="font-mono">
                    {s.path} — {s.reason}
                  </li>
                ))}
              </ul>
            </section>
          )}
        </>
      )}
    </main>
  );
}
