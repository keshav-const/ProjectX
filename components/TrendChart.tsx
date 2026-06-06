"use client";

import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from "recharts";

export interface TrendPoint {
  createdAt: string;
  overall: number;
  cleanCode: number;
  performance: number;
  security: number;
  testing: number;
  architecture: number;
}

interface TrendChartProps {
  points: TrendPoint[];
}

// Single-accent palette per Phase 13 spec: Overall = accent indigo, dimensions
// = desaturated zinc shades. No rainbow.
const COLORS = {
  overall: "var(--accent)",
  cleanCode: "#a1a1aa", // zinc-400
  performance: "#71717a", // zinc-500
  security: "#52525b", // zinc-600
  testing: "#a1a1aa",
  architecture: "#71717a",
};

const AXIS_TICK = { fontSize: 11, fill: "var(--fg-subtle)" } as const;

export function TrendChart({ points }: TrendChartProps) {
  return (
    <div className="h-72 w-full">
      <ResponsiveContainer>
        <LineChart data={points} margin={{ top: 8, right: 16, bottom: 8, left: 0 }}>
          <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" vertical={false} />
          <XAxis
            dataKey="createdAt"
            tick={AXIS_TICK}
            stroke="var(--border)"
            tickFormatter={(v: string) => new Date(v).toLocaleDateString()}
          />
          <YAxis domain={[1, 10]} tick={AXIS_TICK} stroke="var(--border)" />
          <Tooltip
            labelFormatter={(v) =>
              typeof v === "string" ? new Date(v).toLocaleString() : String(v)
            }
            contentStyle={{
              fontSize: 12,
              background: "var(--surface)",
              border: "1px solid var(--border)",
              borderRadius: 6,
              color: "var(--fg)",
            }}
            cursor={{ stroke: "var(--border-hover)" }}
          />
          <Legend
            wrapperStyle={{ fontSize: 11, color: "var(--fg-muted)" }}
            iconType="circle"
          />
          <Line type="monotone" dataKey="overall" stroke={COLORS.overall} strokeWidth={2.5} dot={false} />
          <Line type="monotone" dataKey="cleanCode" stroke={COLORS.cleanCode} strokeWidth={1} dot={false} />
          <Line type="monotone" dataKey="performance" stroke={COLORS.performance} strokeWidth={1} dot={false} />
          <Line type="monotone" dataKey="security" stroke={COLORS.security} strokeWidth={1} dot={false} />
          <Line type="monotone" dataKey="testing" stroke={COLORS.testing} strokeWidth={1} strokeDasharray="3 2" dot={false} />
          <Line type="monotone" dataKey="architecture" stroke={COLORS.architecture} strokeWidth={1} strokeDasharray="3 2" dot={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
