"use client";

import { useEffect } from "react";
import Link from "next/link";
import { AlertTriangle } from "lucide-react";

export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error("App error:", error);
  }, [error]);

  return (
    <main className="flex flex-col flex-1 items-center justify-center px-4 py-10">
      <div className="w-full max-w-md rounded-lg border border-severity-crit/40 bg-surface p-6 flex flex-col gap-4">
        <div className="flex items-center gap-2">
          <AlertTriangle className="h-4 w-4 text-severity-crit" />
          <h1 className="text-lg font-semibold text-fg">Something broke</h1>
        </div>
        <pre className="whitespace-pre-wrap text-xs text-severity-crit font-mono overflow-x-auto">
          {error.message}
        </pre>
        {error.digest && (
          <p className="text-[10px] text-fg-subtle font-mono">
            ref: {error.digest}
          </p>
        )}
        <div className="flex gap-2">
          <button
            type="button"
            onClick={reset}
            className="rounded-md bg-accent px-4 h-10 text-accent-fg text-sm font-semibold hover:bg-accent-hover transition-colors"
          >
            Retry
          </button>
          <Link
            href="/"
            className="rounded-md border border-border bg-surface px-4 h-10 text-sm flex items-center text-fg-muted hover:border-border-hover hover:text-fg transition-colors"
          >
            Home
          </Link>
        </div>
      </div>
    </main>
  );
}
