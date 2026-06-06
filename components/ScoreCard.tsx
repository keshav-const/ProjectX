interface ScoreCardProps {
  label: string;
  score: number; // 1..10
  emphasis?: boolean;
}

function scoreColor(score: number): string {
  if (score >= 8) return "text-success";
  if (score >= 6) return "text-fg";
  if (score >= 4) return "text-severity-med";
  return "text-severity-crit";
}

export function ScoreCard({ label, score, emphasis }: ScoreCardProps) {
  return (
    <div
      className={`flex flex-col gap-1 rounded-lg border p-4 transition-colors ${
        emphasis
          ? "border-accent/60 bg-surface ring-1 ring-accent/20"
          : "border-border bg-surface hover:border-border-hover"
      }`}
    >
      <span className="text-[10px] font-medium uppercase tracking-wider text-fg-subtle">
        {label}
      </span>
      <div className="flex items-baseline gap-1">
        <span className={`text-3xl font-semibold tabular-nums ${scoreColor(score)}`}>
          {score}
        </span>
        <span className="text-xs text-fg-subtle">/10</span>
      </div>
    </div>
  );
}
