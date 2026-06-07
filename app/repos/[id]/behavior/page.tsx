"use client";

import { use, useEffect, useMemo, useState } from "react";
import { BackButton } from "@/components/BackButton";
import { RefreshCw } from "lucide-react";
import {
  OwnershipTable,
  type DirOwnershipView,
} from "@/components/OwnershipTable";
import type { BehaviorMetrics } from "@/lib/behaviorAnalyzer";
import type {
  BehaviorAnalysis,
  InsightSeverity,
} from "@/lib/schemas/behavior";

interface CodeWritingMetricsView {
  sampledCommits: number;
  avgLinesAdded: number;
  avgLinesDeleted: number;
  avgFilesPerCommit: number;
  addToDeleteRatio: number;
  largestCommitLines: number;
  trivialCommitRatio: number;
  commentLineRatio: number;
  todoMarkerCount: number;
  avgAddedLineLength: number;
  narrowCommitRatio: number;
  wideCommitRatio: number;
  topLanguages: { language: string; lines: number }[];
}

interface ContributorReport {
  authorKey: string;
  authorLogin: string | null;
  authorName: string | null;
  avatarUrl: string | null;
  commitCount: number;
  metrics: BehaviorMetrics;
  codeMetrics: CodeWritingMetricsView | null;
  analysis: BehaviorAnalysis;
}

interface RepoBehaviorReport {
  totalCommits: number;
  totalContributors: number;
  qualifyingContributors: number;
  aggregate: { metrics: BehaviorMetrics; analysis: BehaviorAnalysis };
  contributors: ContributorReport[];
  ownership: DirOwnershipView[];
}

interface BehaviorResponse {
  repo: { id: string; owner: string; repoName: string };
  report: RepoBehaviorReport | null;
  note?: string;
  cached: boolean;
  cachedAt?: string;
  error?: string;
}

const SEV_STYLE: Record<InsightSeverity, string> = {
  info: "border-border bg-surface",
  concern: "border-severity-med/40 bg-severity-med/5",
  alert: "border-severity-crit/40 bg-severity-crit/5",
};
const SEV_BADGE: Record<InsightSeverity, string> = {
  info: "bg-surface-2 text-fg-muted",
  concern: "bg-severity-med/15 text-severity-med",
  alert: "bg-severity-crit/15 text-severity-crit",
};
const DOW_NAMES = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const AGGREGATE_TAB = "__aggregate__";

export default function BehaviorPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const [data, setData] = useState<BehaviorResponse | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState<string>(AGGREGATE_TAB);

  const load = (force = false) => {
    setLoading(true);
    setError("");
    fetch(`/api/repos/${id}/behavior${force ? "?force=1" : ""}`)
      .then((r) => r.json())
      .then((d) => {
        if (d.error) setError(d.error);
        else setData(d);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Network error"))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  const view = useMemo(() => {
    if (!data?.report) return null;
    if (activeTab === AGGREGATE_TAB) {
      return {
        title: "All contributors",
        subtitle: `${data.report.totalCommits} commits · ${data.report.totalContributors} authors`,
        metrics: data.report.aggregate.metrics,
        codeMetrics: null as CodeWritingMetricsView | null,
        analysis: data.report.aggregate.analysis,
        avatarUrl: null as string | null,
      };
    }
    const c = data.report.contributors.find((x) => x.authorKey === activeTab);
    if (!c) return null;
    return {
      title: c.authorLogin ?? c.authorName ?? "unknown",
      subtitle: `${c.commitCount} commits · ${(
        (c.commitCount / data.report.totalCommits) *
        100
      ).toFixed(0)}% of repo`,
      metrics: c.metrics,
      codeMetrics: c.codeMetrics,
      analysis: c.analysis,
      avatarUrl: c.avatarUrl,
    };
  }, [data, activeTab]);

  return (
    <main className="mx-auto w-full max-w-5xl flex flex-col gap-6 px-4 py-12">
      <header className="flex flex-col gap-2">
        <BackButton
          href={data ? `/repos/${data.repo.id}` : "/repos"}
          label={data ? `${data.repo.owner}/${data.repo.repoName}` : "Back"}
        />
        <div className="flex items-center justify-between gap-3 flex-wrap">
          <h1 className="text-2xl font-semibold tracking-tight text-fg">
            Developer behavior
          </h1>
          <button
            type="button"
            onClick={() => load(true)}
            disabled={loading}
            title="Bypass cache and re-fetch commits + re-run AI"
            className="inline-flex items-center gap-1.5 rounded-md border border-border bg-surface px-3 py-1.5 text-xs font-medium text-fg-muted hover:border-border-hover hover:text-fg transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>
        <p className="text-sm text-fg-muted">
          Patterns mined from commit history, per contributor. Numbers
          deterministic; interpretation by AI.
        </p>
        {data?.cached && data.cachedAt && (
          <span className="text-[10px] uppercase tracking-wider text-fg-subtle">
            Cached · generated {new Date(data.cachedAt).toLocaleString()}
          </span>
        )}
      </header>

      {loading && (
        <p className="text-sm text-fg-muted">
          Fetching commits + analyzing per contributor… (cached after first run)
        </p>
      )}
      {error && (
        <div className="rounded-md border border-severity-crit/40 bg-severity-crit/5 p-3 text-sm text-severity-crit">
          <strong>Error:</strong> {error}
        </div>
      )}

      {data && !data.report && (
        <p className="text-sm text-fg-muted">{data.note ?? "No data."}</p>
      )}

      {data?.report && (
        <>
          <nav className="flex gap-1.5 flex-wrap border-b border-border pb-2 overflow-x-auto">
            <TabButton
              active={activeTab === AGGREGATE_TAB}
              onClick={() => setActiveTab(AGGREGATE_TAB)}
            >
              All ({data.report.totalCommits})
            </TabButton>
            {data.report.contributors.map((c) => (
              <TabButton
                key={c.authorKey}
                active={activeTab === c.authorKey}
                onClick={() => setActiveTab(c.authorKey)}
              >
                {c.avatarUrl && (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={c.avatarUrl}
                    alt=""
                    className="h-4 w-4 rounded-full"
                  />
                )}
                <span className="truncate max-w-[10rem]">
                  {c.authorLogin ?? c.authorName ?? "unknown"}
                </span>
                <span className="text-fg-subtle">({c.commitCount})</span>
              </TabButton>
            ))}
          </nav>

          {data.report.qualifyingContributors === 0 && (
            <p className="text-xs text-fg-subtle">
              No contributor has ≥5 commits in this repo. Showing aggregate only.
            </p>
          )}

          {activeTab === AGGREGATE_TAB &&
            data.report.ownership &&
            data.report.ownership.length > 0 && (
              <OwnershipTable ownership={data.report.ownership} />
            )}

          {view && (
            <>
              <section className="rounded-lg border border-border bg-surface p-4 flex items-start gap-3">
                {view.avatarUrl && (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={view.avatarUrl}
                    alt=""
                    className="h-10 w-10 rounded-full ring-1 ring-border"
                  />
                )}
                <div className="flex flex-col gap-1 flex-1">
                  <div className="flex items-baseline justify-between gap-2 flex-wrap">
                    <h2 className="text-base font-semibold text-fg">
                      {view.title}
                    </h2>
                    <span className="text-xs text-fg-subtle">
                      {view.subtitle}
                    </span>
                  </div>
                  <p className="text-sm leading-6 text-fg-muted">
                    {view.analysis.summary}
                  </p>
                </div>
              </section>

              <section className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                <Stat label="Commits" value={view.metrics.totalCommits} />
                <Stat
                  label="Per week"
                  value={view.metrics.commitsPerWeek.toFixed(1)}
                />
                <Stat
                  label="Fix ratio"
                  value={`${(view.metrics.fixRatio * 100).toFixed(0)}%`}
                />
                <Stat
                  label="Night owl"
                  value={`${(view.metrics.nightOwlRatio * 100).toFixed(0)}%`}
                />
                <Stat
                  label="Weekend"
                  value={`${(view.metrics.weekendRatio * 100).toFixed(0)}%`}
                />
                <Stat
                  label="Bursts"
                  value={`${(view.metrics.burstRatio * 100).toFixed(0)}%`}
                />
                <Stat
                  label="Avg msg len"
                  value={`${view.metrics.avgMessageLen}c`}
                />
                <Stat
                  label="Low-effort msgs"
                  value={`${(
                    view.metrics.lowEffortMessageRatio * 100
                  ).toFixed(0)}%`}
                />
              </section>

              <section className="flex flex-col gap-3">
                <h2 className="text-xs font-medium uppercase tracking-wider text-fg-subtle">
                  Insights
                </h2>
                <div className="flex flex-col gap-3">
                  {view.analysis.insights.map((ins, i) => (
                    <article
                      key={i}
                      className={`rounded-lg border p-4 flex flex-col gap-2 ${SEV_STYLE[ins.severity]}`}
                    >
                      <div className="flex items-start justify-between gap-3">
                        <h3 className="text-sm font-semibold text-fg">
                          {ins.title}
                        </h3>
                        <span
                          className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] uppercase tracking-wider font-medium ${SEV_BADGE[ins.severity]}`}
                        >
                          {ins.severity}
                        </span>
                      </div>
                      <p className="text-sm text-fg-muted">
                        <span className="font-medium text-fg">Finding: </span>
                        {ins.finding}
                      </p>
                      <p className="text-sm text-fg-muted">
                        <span className="font-medium text-fg">Why it matters: </span>
                        {ins.why}
                      </p>
                      <p className="text-sm text-fg-muted">
                        <span className="font-medium text-fg">Try: </span>
                        {ins.recommendation}
                      </p>
                    </article>
                  ))}
                </div>
              </section>

              <section className="grid sm:grid-cols-2 gap-4">
                <HourChart data={view.metrics.byHour} />
                <DowChart data={view.metrics.byDayOfWeek} />
              </section>

              {view.codeMetrics && (
                <section className="flex flex-col gap-3">
                  <h2 className="text-xs font-medium uppercase tracking-wider text-fg-subtle">
                    Code-writing style{" "}
                    <span className="text-fg-subtle/70">
                      (sampled {view.codeMetrics.sampledCommits} recent commits)
                    </span>
                  </h2>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                    <Stat
                      label="Avg + lines"
                      value={view.codeMetrics.avgLinesAdded}
                    />
                    <Stat
                      label="Avg − lines"
                      value={view.codeMetrics.avgLinesDeleted}
                    />
                    <Stat
                      label="Files/commit"
                      value={view.codeMetrics.avgFilesPerCommit}
                    />
                    <Stat
                      label="Add:del"
                      value={view.codeMetrics.addToDeleteRatio.toFixed(2)}
                    />
                    <Stat
                      label="Biggest commit"
                      value={`${view.codeMetrics.largestCommitLines}L`}
                    />
                    <Stat
                      label="Wide commits"
                      value={`${(view.codeMetrics.wideCommitRatio * 100).toFixed(0)}%`}
                    />
                    <Stat
                      label="Comment ratio"
                      value={`${(view.codeMetrics.commentLineRatio * 100).toFixed(0)}%`}
                    />
                    <Stat
                      label="TODOs added"
                      value={view.codeMetrics.todoMarkerCount}
                    />
                  </div>
                  {view.codeMetrics.topLanguages.length > 0 && (
                    <div className="flex flex-wrap gap-1.5">
                      {view.codeMetrics.topLanguages.map((l) => (
                        <span
                          key={l.language}
                          className="inline-flex items-center gap-1 rounded-full border border-border bg-surface px-2 py-0.5 text-[11px] text-fg-muted"
                        >
                          <span className="text-fg">{l.language}</span>
                          <span className="text-fg-subtle tabular-nums">
                            {l.lines}L
                          </span>
                        </span>
                      ))}
                    </div>
                  )}
                </section>
              )}

              <section className="flex flex-col gap-2">
                <h2 className="text-xs font-medium uppercase tracking-wider text-fg-subtle">
                  Message types
                </h2>
                <div className="grid grid-cols-3 sm:grid-cols-5 gap-2 text-xs">
                  {(
                    Object.entries(view.metrics.byMessageType) as [
                      string,
                      number,
                    ][]
                  )
                    .filter(([, v]) => v > 0)
                    .sort((a, b) => b[1] - a[1])
                    .map(([k, v]) => (
                      <div
                        key={k}
                        className="rounded-md border border-border bg-surface px-2 py-1.5"
                      >
                        <div className="text-fg-subtle uppercase tracking-wider text-[10px]">
                          {k}
                        </div>
                        <div className="font-semibold text-fg tabular-nums">
                          {v}
                        </div>
                      </div>
                    ))}
                </div>
              </section>
            </>
          )}
        </>
      )}
    </main>
  );
}

function TabButton({
  active,
  onClick,
  children,
}: {
  active: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`shrink-0 inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium border transition-colors ${
        active
          ? "border-accent bg-accent text-accent-fg"
          : "border-border bg-surface text-fg-muted hover:border-border-hover hover:text-fg"
      }`}
    >
      {children}
    </button>
  );
}

function Stat({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="rounded-lg border border-border bg-surface p-3">
      <div className="text-[10px] font-medium uppercase tracking-wider text-fg-subtle">
        {label}
      </div>
      <div className="text-lg font-semibold text-fg tabular-nums">{value}</div>
    </div>
  );
}

function HourChart({ data }: { data: number[] }) {
  const max = Math.max(...data, 1);
  return (
    <div className="rounded-lg border border-border bg-surface p-3">
      <div className="text-[10px] font-medium uppercase tracking-wider text-fg-subtle mb-2">
        Commits by hour (IST)
      </div>
      <div className="flex items-end gap-0.5 h-20">
        {data.map((v, i) => {
          const h = (v / max) * 100;
          const night = i >= 22 || i < 5;
          return (
            <div
              key={i}
              title={`${i}:00 — ${v}`}
              className={`flex-1 rounded-sm ${night ? "bg-severity-crit/70" : "bg-accent/60"}`}
              style={{ height: `${h}%`, minHeight: v > 0 ? "2px" : "0" }}
            />
          );
        })}
      </div>
      <div className="flex justify-between text-[10px] text-fg-subtle mt-1 tabular-nums">
        <span>0</span>
        <span>6</span>
        <span>12</span>
        <span>18</span>
        <span>23</span>
      </div>
    </div>
  );
}

function DowChart({ data }: { data: number[] }) {
  const max = Math.max(...data, 1);
  return (
    <div className="rounded-lg border border-border bg-surface p-3">
      <div className="text-[10px] font-medium uppercase tracking-wider text-fg-subtle mb-2">
        Commits by day
      </div>
      <div className="flex items-end gap-1 h-20">
        {data.map((v, i) => {
          const h = (v / max) * 100;
          const weekend = i === 0 || i === 6;
          return (
            <div
              key={i}
              title={`${DOW_NAMES[i]} — ${v}`}
              className={`flex-1 rounded-sm ${weekend ? "bg-severity-med/70" : "bg-accent/60"}`}
              style={{ height: `${h}%`, minHeight: v > 0 ? "2px" : "0" }}
            />
          );
        })}
      </div>
      <div className="flex justify-between text-[10px] text-fg-subtle mt-1">
        {DOW_NAMES.map((d) => (
          <span key={d}>{d}</span>
        ))}
      </div>
    </div>
  );
}
