"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Lock } from "lucide-react";

interface RepoSummary {
  id: string;
  githubUrl: string;
  owner: string;
  repoName: string;
  defaultBranch: string;
  lastAnalyzedAt: string | null;
  analysisCount: number;
  isPrivate?: boolean;
}

export default function ReposPage() {
  const [repos, setRepos] = useState<RepoSummary[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetch("/api/repos")
      .then((r) => r.json())
      .then((d) => {
        if (d.error) setError(d.error);
        else setRepos(d.repos);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Network error"))
      .finally(() => setLoading(false));
  }, []);

  return (
    <main className="mx-auto w-full max-w-5xl flex flex-col gap-6 px-4 py-12">
      <header className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">
          Analyzed repos
        </h1>
        <p className="text-sm text-fg-muted">
          Every repo you've analyzed. Click in for full history, trends, and
          per-contributor behavior.
        </p>
      </header>

      {loading && <p className="text-sm text-fg-muted">Loading…</p>}

      {error && (
        <div className="rounded-md border border-severity-crit/40 bg-severity-crit/5 p-3 text-sm text-severity-crit">
          <strong className="font-medium">Error:</strong> {error}
        </div>
      )}

      {!loading && !error && repos.length === 0 && (
        <p className="text-sm text-fg-muted">
          No repos analyzed yet. Run one from{" "}
          <Link href="/" className="text-accent hover:text-accent-hover">
            the home page
          </Link>
          .
        </p>
      )}

      <ul className="flex flex-col gap-2">
        {repos.map((r) => (
          <li key={r.id}>
            <Link
              href={`/repos/${r.id}`}
              className="block rounded-lg border border-border bg-surface p-4 hover:border-border-hover hover:bg-surface-2/40 transition-colors"
            >
              <div className="flex items-baseline justify-between flex-wrap gap-2">
                <span className="font-medium text-fg flex items-center gap-1.5">
                  {r.owner}/{r.repoName}
                  {r.isPrivate && (
                    <span
                      title="Private"
                      className="inline-flex items-center gap-0.5 rounded bg-surface-2 px-1.5 py-0.5 text-[10px] uppercase tracking-wider text-fg-muted"
                    >
                      <Lock className="h-2.5 w-2.5" />
                      private
                    </span>
                  )}
                </span>
                <span className="text-xs text-fg-subtle">
                  {r.analysisCount} analysis
                  {r.analysisCount === 1 ? "" : "es"} ·{" "}
                  {r.lastAnalyzedAt
                    ? new Date(r.lastAnalyzedAt).toLocaleString()
                    : "—"}
                </span>
              </div>
              <div className="mt-1 font-mono text-xs text-fg-subtle">
                {r.githubUrl} @ {r.defaultBranch}
              </div>
            </Link>
          </li>
        ))}
      </ul>
    </main>
  );
}
