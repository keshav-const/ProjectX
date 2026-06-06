interface CostPillProps {
  usage: {
    prompt: number;
    completion: number;
    cachedPrompt: number;
  };
  // Cost per 1M tokens for gpt-4o-mini (default model). Cached prompt is 50% off.
  inputPer1M?: number;
  outputPer1M?: number;
}

// Compute approximate USD cost. Real cost may differ slightly per OpenAI billing —
// this is for awareness, not invoicing.
export function CostPill({
  usage,
  inputPer1M = 0.15,
  outputPer1M = 0.6,
}: CostPillProps) {
  const cachedDiscount = usage.cachedPrompt * (inputPer1M / 2 / 1_000_000);
  const uncachedInput =
    (usage.prompt - usage.cachedPrompt) * (inputPer1M / 1_000_000);
  const output = usage.completion * (outputPer1M / 1_000_000);
  const total = cachedDiscount + uncachedInput + output;
  const cacheHitPct =
    usage.prompt === 0 ? 0 : (usage.cachedPrompt / usage.prompt) * 100;

  return (
    <div className="rounded-lg border border-border bg-surface p-3 text-xs flex flex-col gap-1">
      <div className="text-[10px] font-medium uppercase tracking-wider text-fg-subtle">
        Approx cost
      </div>
      <div className="flex items-baseline gap-2">
        <span className="text-lg font-semibold text-fg tabular-nums">
          ${total.toFixed(4)}
        </span>
        <span className="text-fg-subtle tabular-nums">
          {usage.prompt.toLocaleString()} in · {usage.completion.toLocaleString()} out
        </span>
      </div>
      {usage.cachedPrompt > 0 && (
        <div className="text-[10px] text-success">
          {cacheHitPct.toFixed(0)}% prompt cache hit
        </div>
      )}
    </div>
  );
}
