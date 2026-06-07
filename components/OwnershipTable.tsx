"use client";

import { AlertTriangle, Folder, Info } from "lucide-react";

export interface DirOwnershipView {
  path: string;
  totalChurn: number;
  fileCount: number;
  contributors: {
    author: string;
    avatarUrl: string | null;
    churn: number;
    share: number;
  }[];
  busFactor: number;
}

interface OwnershipTableProps {
  ownership: DirOwnershipView[];
}

// Stable per-author color from a small palette so the same person stays the
// same band across rows.
const PALETTE = [
  "var(--accent)",
  "#22d3ee", // cyan-400
  "#4ade80", // emerald-400
  "#fbbf24", // amber-400
  "#fb923c", // orange-400
  "#f472b6", // pink-400
  "#a78bfa", // violet-400
  "#94a3b8", // slate-400
];

function colorFor(author: string, index: Map<string, number>): string {
  let i = index.get(author);
  if (i === undefined) {
    i = index.size;
    index.set(author, i);
  }
  return PALETTE[i % PALETTE.length];
}

export function OwnershipTable({ ownership }: OwnershipTableProps) {
  if (ownership.length === 0) return null;
  const colorIndex = new Map<string, number>();
  // Pre-seed palette in order of overall churn across all dirs so the dominant
  // contributor gets the accent color.
  const overall = new Map<string, number>();
  for (const d of ownership) {
    for (const c of d.contributors) {
      overall.set(c.author, (overall.get(c.author) ?? 0) + c.churn);
    }
  }
  for (const [author] of [...overall.entries()].sort((a, b) => b[1] - a[1])) {
    colorFor(author, colorIndex);
  }

  return (
    <section className="flex flex-col gap-3">
      <div className="flex items-baseline justify-between">
        <h2 className="text-xs font-medium uppercase tracking-wider text-fg-subtle">
          File ownership · bus factor
        </h2>
        <span className="text-xs text-fg-subtle">
          {ownership.length} director{ownership.length === 1 ? "y" : "ies"}
        </span>
      </div>

      <div className="rounded-md border border-border bg-surface-2/40 p-3 flex gap-2 text-xs text-fg-muted leading-relaxed">
        <Info className="h-3.5 w-3.5 mt-0.5 shrink-0 text-fg-subtle" />
        <div>
          <span className="font-medium text-fg">Bus factor</span> = smallest
          number of contributors whose combined work covers ≥80% of a
          directory&apos;s churn. Lower number = more knowledge concentrated in
          fewer people = bigger risk if they leave.{" "}
          <span className="text-severity-crit">1</span> = single owner (high
          risk).{" "}
          <span className="text-severity-med">2</span> = two people share most
          of it (moderate). Higher = healthier spread.
        </div>
      </div>

      <div className="rounded-lg border border-border bg-surface overflow-hidden">
        <table className="w-full text-sm">
          <thead className="border-b border-border bg-surface-2/40">
            <tr className="text-[10px] uppercase tracking-wider text-fg-subtle">
              <th className="text-left font-medium px-3 py-2">Directory</th>
              <th className="text-right font-medium px-3 py-2 hidden sm:table-cell">
                Files
              </th>
              <th className="text-right font-medium px-3 py-2">Churn</th>
              <th className="text-left font-medium px-3 py-2 w-2/5">
                Ownership
              </th>
              <th className="text-right font-medium px-3 py-2">Bus</th>
            </tr>
          </thead>
          <tbody>
            {ownership.map((d) => (
              <tr
                key={d.path}
                className="border-b border-border/50 last:border-b-0 hover:bg-surface-2/30 transition-colors"
              >
                <td className="px-3 py-2">
                  <span className="inline-flex items-center gap-1.5 font-mono text-xs text-fg">
                    <Folder className="h-3 w-3 text-fg-subtle" />
                    {d.path}
                  </span>
                </td>
                <td className="px-3 py-2 text-right text-xs text-fg-muted tabular-nums hidden sm:table-cell">
                  {d.fileCount}
                </td>
                <td className="px-3 py-2 text-right text-xs text-fg-muted tabular-nums">
                  {d.totalChurn.toLocaleString()}
                </td>
                <td className="px-3 py-2">
                  <OwnershipBar
                    contributors={d.contributors}
                    colorIndex={colorIndex}
                  />
                </td>
                <td className="px-3 py-2 text-right">
                  <BusBadge busFactor={d.busFactor} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <Legend
        contributors={[...overall.entries()]
          .sort((a, b) => b[1] - a[1])
          .slice(0, 8)
          .map(([author]) => ({
            author,
            color: colorFor(author, colorIndex),
          }))}
      />
    </section>
  );
}

function OwnershipBar({
  contributors,
  colorIndex,
}: {
  contributors: DirOwnershipView["contributors"];
  colorIndex: Map<string, number>;
}) {
  // Top 3 by share, group the rest as "other".
  const top = contributors.slice(0, 3);
  const restShare = contributors.slice(3).reduce((s, c) => s + c.share, 0);

  return (
    <div className="flex flex-col gap-1">
      <div
        className="flex h-2 rounded-full overflow-hidden bg-bg ring-1 ring-border"
        title={contributors
          .map((c) => `${c.author}: ${(c.share * 100).toFixed(0)}%`)
          .join("\n")}
      >
        {top.map((c) => (
          <div
            key={c.author}
            style={{
              width: `${c.share * 100}%`,
              background: colorFor(c.author, colorIndex),
            }}
          />
        ))}
        {restShare > 0 && (
          <div
            style={{ width: `${restShare * 100}%`, background: "#52525b" }}
          />
        )}
      </div>
      <div className="text-[11px] text-fg-subtle truncate">
        {top
          .map((c) => `${c.author} ${(c.share * 100).toFixed(0)}%`)
          .join(" · ")}
      </div>
    </div>
  );
}

function BusBadge({ busFactor }: { busFactor: number }) {
  if (busFactor === 1) {
    return (
      <span
        title="One contributor covers ≥80% of churn here. If they leave, knowledge is gone."
        className="inline-flex items-center gap-1 rounded-full bg-severity-crit/15 px-2 py-0.5 text-[10px] font-medium text-severity-crit"
      >
        <AlertTriangle className="h-3 w-3" />1
      </span>
    );
  }
  if (busFactor === 2) {
    return (
      <span
        title="Two contributors together cover ≥80% of churn. Moderate concentration risk."
        className="inline-flex rounded-full bg-severity-med/15 px-2 py-0.5 text-[10px] font-medium text-severity-med tabular-nums"
      >
        2
      </span>
    );
  }
  return (
    <span
      title={`${busFactor} contributors together cover ≥80% of churn. Healthy spread.`}
      className="inline-flex rounded-full bg-surface-2 px-2 py-0.5 text-[10px] font-medium text-fg-muted tabular-nums"
    >
      {busFactor}
    </span>
  );
}

function Legend({
  contributors,
}: {
  contributors: { author: string; color: string }[];
}) {
  if (contributors.length === 0) return null;
  return (
    <div className="flex flex-wrap gap-2 text-[11px] text-fg-muted">
      {contributors.map((c) => (
        <span key={c.author} className="inline-flex items-center gap-1.5">
          <span
            className="h-2 w-2 rounded-full"
            style={{ background: c.color }}
          />
          {c.author}
        </span>
      ))}
    </div>
  );
}
