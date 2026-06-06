"use client";

import { use, useEffect, useState } from "react";
import { ArrowUp, ArrowDown, Minus } from "lucide-react";
import { BackButton } from "@/components/BackButton";
import { TrendChart, type TrendPoint } from "@/components/TrendChart";
import { IssueCard } from "@/components/IssueCard";
import type { Issue } from "@/lib/schemas/issue";

interface ScoreDelta {
  dimension: string;
  current: number;
  previous: number;
  delta: number;
  deltaPct: number;
  direction: "up" | "down" | "flat";
}

interface IssueDiff {
  newIssues: Issue[];
  fixedIssues: Issue[];
  unchanged: number;
}

interface TrendsResponse {
  repo: { id: string; githubUrl: string; owner: string; repoName: string };
  timeseries: {
    id: string;
    createdAt: string;
    scores: {
      overall: number;
      cleanCode: number;
      performance: number;
      security: number;
      testing: number;
      architecture: number;
    };
    issueCount: number;
  }[];
  delta: ScoreDelta[] | null;
  issueDiff: IssueDiff | null;
}

const DIM_LABEL: Record<string, string> = {
  overall: "Overall",
  cleanCode: "Clean Code",
  performance: "Performance",
  security: "Security",
  testing: "Testing",
  architecture: "Architecture",
};

export default function TrendsPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const [data, setData] = useState<TrendsResponse | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetch(`/api/repos/${id}/trends`)
      .then((r) => r.json())
      .then((d) => {
        if (d.error) setError(d.error);
        else setData(d);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Network error"))
      .finally(() => setLoading(false));
  }, [id]);

  const points: TrendPoint[] =
    data?.timeseries.map((t) => ({
      createdAt: t.createdAt,
      overall: t.scores.overall,
      cleanCode: t.scores.cleanCode,
      performance: t.scores.performance,
      security: t.scores.security,
      testing: t.scores.testing,
      architecture: t.scores.architecture,
    })) ?? [];

  return (
    <main className="mx-auto w-full max-w-5xl flex flex-col gap-6 px-4 py-12">
      <header className="flex flex-col gap-2">
        <BackButton
          href={data ? `/repos/${data.repo.id}` : "/repos"}
          label={
            data ? `${data.repo.owner}/${data.repo.repoName}` : "Back"
          }
        />
        <h1 className="text-2xl font-semibold tracking-tight text-fg">Trends</h1>
      </header>

      {loading && <p className="text-sm text-fg-muted">Loading…</p>}
      {error && (
        <div className="rounded-md border border-severity-crit/40 bg-severity-crit/5 p-3 text-sm text-severity-crit">
          <strong>Error:</strong> {error}
        </div>
      )}

      {data && points.length < 2 && (
        <p className="text-sm text-fg-muted">
          Run at least 2 analyses to see trends. Currently {points.length}.
        </p>
      )}

      {data && points.length >= 2 && (
        <>
          <section className="rounded-lg border border-border bg-surface p-4">
            <TrendChart points={points} />
          </section>

          {data.delta && (
            <section className="flex flex-col gap-3">
              <h2 className="text-xs font-medium uppercase tracking-wider text-fg-subtle">
                Latest vs previous
              </h2>
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2">
                {data.delta.map((d) => (
                  <DeltaPill
                    key={d.dimension}
                    label={DIM_LABEL[d.dimension] ?? d.dimension}
                    delta={d}
                  />
                ))}
              </div>
            </section>
          )}

          {data.issueDiff && (
            <section className="flex flex-col gap-3">
              <div className="flex items-baseline justify-between">
                <h2 className="text-xs font-medium uppercase tracking-wider text-fg-subtle">
                  Issue diff vs previous
                </h2>
                <span className="text-xs text-fg-subtle">
                  +{data.issueDiff.newIssues.length} new · −{data.issueDiff.fixedIssues.length} fixed · {data.issueDiff.unchanged} unchanged
                </span>
              </div>

              {data.issueDiff.newIssues.length > 0 && (
                <div className="flex flex-col gap-2">
                  <h3 className="text-[10px] font-semibold uppercase tracking-wider text-severity-crit">
                    New regressions
                  </h3>
                  <div className="flex flex-col gap-2">
                    {data.issueDiff.newIssues.map((issue, i) => (
                      <IssueCard
                        key={`new-${i}`}
                        issue={issue}
                        defaultOpen={i === 0}
                      />
                    ))}
                  </div>
                </div>
              )}

              {data.issueDiff.fixedIssues.length > 0 && (
                <div className="flex flex-col gap-2">
                  <h3 className="text-[10px] font-semibold uppercase tracking-wider text-success">
                    Fixed since last run
                  </h3>
                  <ul className="text-xs text-fg-subtle space-y-1">
                    {data.issueDiff.fixedIssues.map((i, k) => (
                      <li key={k} className="font-mono">
                        {i.filePath}:{i.lineStart} — {i.title}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </section>
          )}
        </>
      )}
    </main>
  );
}

function DeltaPill({ label, delta }: { label: string; delta: ScoreDelta }) {
  const color =
    delta.direction === "up"
      ? "text-success"
      : delta.direction === "down"
        ? "text-severity-crit"
        : "text-fg-subtle";
  const Icon =
    delta.direction === "up"
      ? ArrowUp
      : delta.direction === "down"
        ? ArrowDown
        : Minus;
  return (
    <div className="rounded-lg border border-border bg-surface p-3">
      <div className="text-[10px] font-medium uppercase tracking-wider text-fg-subtle">
        {label}
      </div>
      <div className="flex items-baseline gap-1.5">
        <span className="text-lg font-semibold text-fg tabular-nums">
          {delta.current}
        </span>
        <span
          className={`inline-flex items-center gap-0.5 text-xs font-medium ${color}`}
        >
          <Icon className="h-3 w-3" />
          {Math.abs(delta.delta)}
          {delta.deltaPct !== 0 && (
            <span className="ml-0.5 opacity-70">
              ({delta.deltaPct > 0 ? "+" : ""}
              {delta.deltaPct.toFixed(0)}%)
            </span>
          )}
        </span>
      </div>
    </div>
  );
}
