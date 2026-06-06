"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { useSession, signIn } from "next-auth/react";
import { ArrowRight, ExternalLink, Lock, Globe } from "lucide-react";
import { ScoreCard } from "@/components/ScoreCard";
import { IssueCard } from "@/components/IssueCard";
import { RepoPicker } from "@/components/RepoPicker";
import type { Issue, IssueCategory } from "@/lib/schemas/issue";

interface AnalyzeResponse {
  repoUrl: string;
  owner: string;
  repo: string;
  branch: string;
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
  perFileRuns: {
    filePath: string;
    category: IssueCategory;
    score: number;
    error?: string;
  }[];
  analysisId: string | null;
  repoId: string | null;
  persistedError: string | null;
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

export default function Home() {
  const { data: session, status } = useSession();
  const [repoUrl, setRepoUrl] = useState("");
  const [data, setData] = useState<AnalyzeResponse | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [filter, setFilter] = useState<"all" | IssueCategory>("all");
  const authed = status === "authenticated";
  const privateAccess =
    (session as { privateAccess?: boolean } | null)?.privateAccess === true;

  async function handleAnalyze() {
    setError("");
    setData(null);
    setLoading(true);
    try {
      const res = await fetch("/api/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ repoUrl }),
      });
      const json = await res.json();
      if (!res.ok) {
        setError(json.error ?? `Request failed (${res.status})`);
      } else {
        setData(json as AnalyzeResponse);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Network error");
    } finally {
      setLoading(false);
    }
  }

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
        <h1 className="text-3xl font-semibold tracking-tight text-fg">
          Review any repository.
        </h1>
        <p className="text-sm text-fg-muted max-w-2xl">
          Five specialist agents, deterministic scoring, per-contributor behavior
          insights. Public or private — owner & admins only.
        </p>
      </header>

      {!authed && (
        <Banner tone="info">
          Sign in with GitHub from the top right to analyze repos. Your token
          stays server-side and is never logged by OpenAI.
        </Banner>
      )}

      {authed && (
        <div className="rounded-md border border-border bg-surface px-3 py-2.5 text-sm flex items-center justify-between gap-3 flex-wrap">
          <span className="flex items-center gap-2 text-fg-muted">
            {privateAccess ? (
              <Lock className="h-3.5 w-3.5 text-accent" />
            ) : (
              <Globe className="h-3.5 w-3.5 text-fg-subtle" />
            )}
            <span>
              <span className="text-fg font-medium">
                {privateAccess ? "Private + public" : "Public only"}
              </span>{" "}
              <span className="text-fg-subtle">access</span>
            </span>
          </span>
          <button
            type="button"
            onClick={() =>
              signIn("github", undefined, {
                scope: privateAccess
                  ? "read:user user:email public_repo"
                  : "read:user user:email repo",
              })
            }
            className="shrink-0 rounded-md border border-border bg-bg px-3 py-1 text-xs font-medium text-fg-muted hover:border-accent hover:text-accent transition-colors"
          >
            {privateAccess ? "Switch to public-only" : "Enable private repos"}
          </button>
        </div>
      )}

      <div className="flex flex-col sm:flex-row gap-2">
        <input
          type="url"
          value={repoUrl}
          onChange={(e) => setRepoUrl(e.target.value)}
          placeholder="https://github.com/owner/repo"
          disabled={!authed}
          className="flex-1 rounded-md border border-border bg-surface px-3 h-11 text-sm text-fg placeholder:text-fg-subtle focus:outline-none focus:border-accent disabled:opacity-50"
        />
        {authed && <RepoPicker onPick={setRepoUrl} />}
        <button
          type="button"
          onClick={handleAnalyze}
          disabled={loading || !repoUrl.trim() || !authed}
          className="inline-flex items-center justify-center gap-1.5 rounded-md bg-accent px-5 h-11 text-sm font-semibold text-accent-fg hover:bg-accent-hover transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
        >
          {loading ? "Analyzing…" : "Analyze"}
          {!loading && <ArrowRight className="h-3.5 w-3.5" />}
        </button>
      </div>

      {loading && (
        <p className="text-sm text-fg-muted">
          Chunking files, dispatching 5 agents per chunk. Larger repos take 2–4
          minutes.
        </p>
      )}

      {error && <Banner tone="error">{error}</Banner>}

      {data && (
        <>
          {data.persistedError && (
            <Banner tone="warn">Not saved: {data.persistedError}</Banner>
          )}
          {data.analysisId && (
            <div className="rounded-md border border-success/30 bg-success/5 p-3 text-xs text-success flex items-center justify-between">
              <span>Saved.</span>
              <div className="flex gap-3">
                <Link
                  href={`/analyses/${data.analysisId}`}
                  className="inline-flex items-center gap-1 hover:text-fg transition-colors"
                >
                  Open
                  <ExternalLink className="h-3 w-3" />
                </Link>
                {data.repoId && (
                  <Link
                    href={`/repos/${data.repoId}`}
                    className="hover:text-fg transition-colors"
                  >
                    All analyses
                  </Link>
                )}
              </div>
            </div>
          )}

          <section className="flex flex-col gap-3">
            <div className="flex items-baseline justify-between">
              <h2 className="text-xs font-medium uppercase tracking-wider text-fg-subtle">
                Scores
              </h2>
              <span className="text-xs text-fg-subtle font-mono">
                {data.owner}/{data.repo} @ {data.branch} ·{" "}
                {data.filesAnalyzed.length} file
                {data.filesAnalyzed.length === 1 ? "" : "s"}
              </span>
            </div>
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
                    githubBase={{
                      owner: data.owner,
                      repo: data.repo,
                      branch: data.branch,
                    }}
                  />
                ))}
              </div>
            )}
          </section>

          {data.filesSkipped.length > 0 && (
            <DetailList
              title={`Skipped files (${data.filesSkipped.length})`}
              items={data.filesSkipped.map(
                (s) => `${s.path} — ${s.reason}`,
              )}
            />
          )}

          {data.perFileRuns.some((r) => r.error) && (
            <DetailList
              title="Agent failures"
              items={data.perFileRuns
                .filter((r) => r.error)
                .map((r) => `${r.filePath} · ${r.category} — ${r.error}`)}
            />
          )}
        </>
      )}
    </main>
  );
}

function Banner({
  tone,
  children,
}: {
  tone: "info" | "warn" | "error";
  children: React.ReactNode;
}) {
  const styles = {
    info: "border-accent/30 bg-accent/5 text-fg",
    warn: "border-severity-med/40 bg-severity-med/5 text-severity-med",
    error: "border-severity-crit/40 bg-severity-crit/5 text-severity-crit",
  }[tone];
  return (
    <div
      className={`rounded-md border p-3 text-sm flex items-center justify-between gap-3 ${styles}`}
    >
      {children}
    </div>
  );
}

function DetailList({ title, items }: { title: string; items: string[] }) {
  return (
    <section className="flex flex-col gap-2">
      <h2 className="text-xs font-medium uppercase tracking-wider text-fg-subtle">
        {title}
      </h2>
      <ul className="text-xs text-fg-subtle space-y-1">
        {items.map((it, i) => (
          <li key={i} className="font-mono">
            {it}
          </li>
        ))}
      </ul>
    </section>
  );
}
