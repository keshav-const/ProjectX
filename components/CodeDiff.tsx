"use client";

import { useState } from "react";
import { Check, Copy } from "lucide-react";

interface CodeDiffProps {
  current: string;
  suggested: string;
  startLine?: number;
}

export function CodeDiff({ current, suggested, startLine }: CodeDiffProps) {
  const [copied, setCopied] = useState(false);

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(suggested);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // ignore
    }
  }

  return (
    <div className="grid gap-3 md:grid-cols-2">
      <div className="flex flex-col gap-1.5">
        <span className="text-[10px] font-medium uppercase tracking-wider text-severity-crit">
          Current{startLine ? ` · line ${startLine}+` : ""}
        </span>
        <pre className="overflow-x-auto rounded-md border border-severity-crit/30 bg-severity-crit/5 p-3 text-xs leading-5 font-mono text-fg">
          <code>{current}</code>
        </pre>
      </div>
      <div className="flex flex-col gap-1.5">
        <div className="flex items-center justify-between">
          <span className="text-[10px] font-medium uppercase tracking-wider text-success">
            Suggested
          </span>
          <button
            type="button"
            onClick={handleCopy}
            className="inline-flex items-center gap-1 rounded-md border border-border bg-surface px-2 py-0.5 text-[11px] text-fg-muted hover:border-border-hover hover:text-fg transition-colors"
          >
            {copied ? (
              <Check className="h-3 w-3 text-success" />
            ) : (
              <Copy className="h-3 w-3" />
            )}
            {copied ? "Copied" : "Copy"}
          </button>
        </div>
        <pre className="overflow-x-auto rounded-md border border-success/30 bg-success/5 p-3 text-xs leading-5 font-mono text-fg">
          <code>{suggested}</code>
        </pre>
      </div>
    </div>
  );
}
