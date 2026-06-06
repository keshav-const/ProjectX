"use client";

import { use, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, Users, LineChart as LineIcon } from "lucide-react";
import { BackButton } from "@/components/BackButton";

interface AnalysisSummary {
  id: string;
  createdAt: string;
  branch: string;
  scores: {
    overall: number;
    cleanCode: number;
    performance: number;
    security: number;
    testing: number;
    architecture: number;
  };
  issueCount: number;
  filesAnalyzedCount: number;
  filesSkippedCount: number;
}

interface RepoDetail {
  id: string;
  githubUrl: string;
  owner: string;
  repoName: string;
  defaultBranch: string;
  lastAnalyzedAt: string | null;
}

export default function RepoDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const [repo, setRepo] = useState<RepoDetail | null>(null);
  const [analyses, setAnalyses] = useState<AnalysisSummary[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetch(`/api/repos/${id}`)
      .then((r) => r.json())
      .then((d) => {
        if (d.error) setError(d.error);
        else {
          setRepo(d.repo);
          setAnalyses(d.analyses);
        }
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Network error"))
      .finally(() => setLoading(false));
  }, [id]);

  return (
    <main className="mx-auto w-full max-w-5xl flex flex-col gap-6 px-4 py-12">
      <header className="flex items-start justify-between gap-3 flex-wrap">
        <div className="flex flex-col gap-2">
          <BackButton href="/repos" label="All repos" />
          <h1 className="text-2xl font-semibold tracking-tight text-fg">
            {repo ? `${repo.owner}/${repo.repoName}` : "Loading…"}
          </h1>
          {repo && (
            <a
              href={repo.githubUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="font-mono text-xs text-fg-subtle hover:text-accent transition-colors"
            >
              {repo.githubUrl}
            </a>
          )}
        </div>
        {repo && (
          <div className="flex gap-2 shrink-0">
            <Link
              href={`/repos/${repo.id}/behavior`}
              className="inline-flex items-center gap-1.5 rounded-md border border-border bg-surface px-3 py-2 text-sm text-fg-muted hover:border-border-hover hover:text-fg transition-colors"
            >
              <Users className="h-3.5 w-3.5" />
              Behavior
            </Link>
            {analyses.length >= 2 && (
              <Link
                href={`/repos/${repo.id}/trends`}
                className="inline-flex items-center gap-1.5 rounded-md border border-border bg-surface px-3 py-2 text-sm text-fg-muted hover:border-border-hover hover:text-fg transition-colors"
              >
                <LineIcon className="h-3.5 w-3.5" />
                Trends
              </Link>
            )}
          </div>
        )}
      </header>

      {loading && <p className="text-sm text-fg-muted">Loading…</p>}

      {error && (
        <div className="rounded-md border border-severity-crit/40 bg-severity-crit/5 p-3 text-sm text-severity-crit">
          <strong className="font-medium">Error:</strong> {error}
        </div>
      )}

      {!loading && analyses.length === 0 && !error && (
        <p className="text-sm text-fg-muted">No analyses yet.</p>
      )}

      <ul className="flex flex-col gap-2">
        {analyses.map((a) => (
          <li key={a.id}>
            <Link
              href={`/analyses/${a.id}`}
              className="group grid grid-cols-2 md:grid-cols-7 gap-2 rounded-lg border border-border bg-surface p-4 hover:border-border-hover hover:bg-surface-2/40 transition-colors"
            >
              <span className="col-span-2 text-sm text-fg flex items-center gap-2">
                {new Date(a.createdAt).toLocaleString()}
                <ArrowRight className="h-3 w-3 opacity-0 group-hover:opacity-100 text-accent transition-opacity" />
              </span>
              <ScorePill label="Overall" score={a.scores.overall} />
              <ScorePill label="Clean" score={a.scores.cleanCode} />
              <ScorePill label="Perf" score={a.scores.performance} />
              <ScorePill label="Sec" score={a.scores.security} />
              <ScorePill label="Arch" score={a.scores.architecture} />
              <span className="col-span-2 md:col-span-7 text-xs text-fg-subtle">
                {a.issueCount} issue{a.issueCount === 1 ? "" : "s"} ·{" "}
                {a.filesAnalyzedCount} file
                {a.filesAnalyzedCount === 1 ? "" : "s"} · branch {a.branch}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </main>
  );
}

function ScorePill({ label, score }: { label: string; score: number }) {
  const color =
    score >= 8
      ? "text-success"
      : score >= 6
        ? "text-fg"
        : score >= 4
          ? "text-severity-med"
          : "text-severity-crit";
  return (
    <div className="flex flex-col items-start">
      <span className="text-[10px] font-medium uppercase tracking-wider text-fg-subtle">
        {label}
      </span>
      <span className={`text-lg font-semibold tabular-nums ${color}`}>
        {score}
      </span>
    </div>
  );
}
