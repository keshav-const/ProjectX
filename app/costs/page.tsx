"use client";

import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

interface CostSummary {
  totalUsd: number;
  totalTokens: number;
  analysisCount: number;
  byDay: { date: string; usd: number; analyses: number }[];
  byRepo: { repo: string; usd: number; tokens: number; analyses: number }[];
}

export default function CostsPage() {
  const [data, setData] = useState<CostSummary | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetch("/api/cost-summary")
      .then((r) => r.json())
      .then((d) => {
        if (d.error) setError(d.error);
        else setData(d);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Network error"))
      .finally(() => setLoading(false));
  }, []);

  return (
    <main className="mx-auto w-full max-w-5xl flex flex-col gap-6 px-4 py-12">
      <header className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">Costs</h1>
        <p className="text-sm text-fg-muted">
          Approximate USD spend on OpenAI across all your analyses. Computed
          from stored token usage; cached-prompt discount applied.
        </p>
      </header>

      {loading && <p className="text-sm text-fg-muted">Loading…</p>}
      {error && (
        <div className="rounded-md border border-severity-crit/40 bg-severity-crit/5 p-3 text-sm text-severity-crit">
          <strong>Error:</strong> {error}
        </div>
      )}

      {data && (
        <>
          <section className="grid grid-cols-2 sm:grid-cols-3 gap-3">
            <Stat label="Total spend" value={`$${data.totalUsd.toFixed(4)}`} />
            <Stat
              label="Total tokens"
              value={data.totalTokens.toLocaleString()}
            />
            <Stat
              label="Analyses"
              value={data.analysisCount.toLocaleString()}
            />
          </section>

          {data.byDay.length > 0 && (
            <section className="flex flex-col gap-3">
              <h2 className="text-xs font-medium uppercase tracking-wider text-fg-subtle">
                Spend by day
              </h2>
              <div className="h-64 rounded-lg border border-border bg-surface p-3">
                <ResponsiveContainer>
                  <BarChart
                    data={data.byDay}
                    margin={{ top: 8, right: 8, bottom: 8, left: 0 }}
                  >
                    <CartesianGrid
                      stroke="var(--border)"
                      strokeDasharray="3 3"
                      vertical={false}
                    />
                    <XAxis
                      dataKey="date"
                      tick={{ fontSize: 11, fill: "var(--fg-subtle)" }}
                      stroke="var(--border)"
                    />
                    <YAxis
                      tick={{ fontSize: 11, fill: "var(--fg-subtle)" }}
                      stroke="var(--border)"
                      tickFormatter={(v: number) => `$${v.toFixed(2)}`}
                    />
                    <Tooltip
                      contentStyle={{
                        fontSize: 12,
                        background: "var(--surface)",
                        border: "1px solid var(--border)",
                        borderRadius: 6,
                        color: "var(--fg)",
                      }}
                      cursor={{ fill: "var(--surface-2)" }}
                      formatter={(v) => [
                        `$${(typeof v === "number" ? v : 0).toFixed(4)}`,
                        "Spend",
                      ]}
                    />
                    <Bar dataKey="usd" fill="var(--accent)" radius={[3, 3, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </section>
          )}

          {data.byRepo.length > 0 && (
            <section className="flex flex-col gap-3">
              <h2 className="text-xs font-medium uppercase tracking-wider text-fg-subtle">
                Spend by repo
              </h2>
              <div className="rounded-lg border border-border bg-surface overflow-hidden">
                <table className="w-full text-sm">
                  <thead className="border-b border-border bg-surface-2/40">
                    <tr className="text-[10px] uppercase tracking-wider text-fg-subtle">
                      <th className="text-left font-medium px-3 py-2">Repo</th>
                      <th className="text-right font-medium px-3 py-2 hidden sm:table-cell">
                        Analyses
                      </th>
                      <th className="text-right font-medium px-3 py-2 hidden sm:table-cell">
                        Tokens
                      </th>
                      <th className="text-right font-medium px-3 py-2">Spend</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.byRepo.map((r) => (
                      <tr
                        key={r.repo}
                        className="border-b border-border/50 last:border-b-0 hover:bg-surface-2/30 transition-colors"
                      >
                        <td className="px-3 py-2 font-mono text-xs text-fg">
                          {r.repo}
                        </td>
                        <td className="px-3 py-2 text-right text-xs text-fg-muted tabular-nums hidden sm:table-cell">
                          {r.analyses}
                        </td>
                        <td className="px-3 py-2 text-right text-xs text-fg-muted tabular-nums hidden sm:table-cell">
                          {r.tokens.toLocaleString()}
                        </td>
                        <td className="px-3 py-2 text-right text-xs text-fg tabular-nums">
                          ${r.usd.toFixed(4)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          {data.analysisCount === 0 && (
            <p className="text-sm text-fg-muted">
              No analyses yet. Cost tracking starts after your first analysis.
            </p>
          )}
        </>
      )}
    </main>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-border bg-surface p-3">
      <div className="text-[10px] font-medium uppercase tracking-wider text-fg-subtle">
        {label}
      </div>
      <div className="text-lg font-semibold text-fg tabular-nums">{value}</div>
    </div>
  );
}
