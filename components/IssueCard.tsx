"use client";

import { useState } from "react";
import { ChevronDown, ExternalLink } from "lucide-react";
import type { Issue, Severity } from "@/lib/schemas/issue";
import { CodeDiff } from "./CodeDiff";

const severityStyles: Record<Severity, string> = {
  low: "bg-surface-2 text-fg-muted",
  medium: "bg-severity-med/15 text-severity-med",
  high: "bg-severity-high/15 text-severity-high",
  critical: "bg-severity-crit/15 text-severity-crit",
};

const categoryLabel: Record<Issue["category"], string> = {
  cleanCode: "Clean Code",
  performance: "Performance",
  security: "Security",
  testing: "Testing",
  architecture: "Architecture",
};

interface IssueCardProps {
  issue: Issue;
  defaultOpen?: boolean;
  githubBase?: { owner: string; repo: string; branch: string };
}

export function IssueCard({
  issue,
  defaultOpen = false,
  githubBase,
}: IssueCardProps) {
  const [open, setOpen] = useState(defaultOpen);
  const ghUrl = githubBase
    ? `https://github.com/${githubBase.owner}/${githubBase.repo}/blob/${githubBase.branch}/${issue.filePath}#L${issue.lineStart}${
        issue.lineEnd !== issue.lineStart ? `-L${issue.lineEnd}` : ""
      }`
    : null;

  return (
    <article className="overflow-hidden rounded-lg border border-border bg-surface transition-colors hover:border-border-hover">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="w-full flex items-start gap-3 p-4 text-left"
        aria-expanded={open}
      >
        <span
          className={`mt-0.5 inline-flex shrink-0 items-center rounded-full px-2 py-0.5 text-[10px] font-medium uppercase tracking-wider ${severityStyles[issue.severity]}`}
        >
          {issue.severity}
        </span>
        <div className="flex flex-col gap-1 flex-1 min-w-0">
          <h3 className="text-sm font-medium text-fg leading-snug">
            {issue.title}
          </h3>
          <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-fg-subtle">
            <span className="font-mono text-fg-muted">
              {issue.filePath}:{issue.lineStart}
              {issue.lineEnd !== issue.lineStart ? `-${issue.lineEnd}` : ""}
            </span>
            <span>{categoryLabel[issue.category]}</span>
            <span>AI finding · not reproduced</span>
            <span>~{issue.effortMinutes} min</span>
          </div>
        </div>
        <ChevronDown
          className={`h-4 w-4 mt-0.5 shrink-0 text-fg-subtle transition-transform ${open ? "rotate-180" : ""}`}
        />
      </button>

      {open && (
        <div className="border-t border-border p-4 flex flex-col gap-5">
          {ghUrl && (
            <a
              href={ghUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="self-start inline-flex items-center gap-1.5 text-xs font-medium text-accent hover:text-accent-hover transition-colors"
            >
              <ExternalLink className="h-3 w-3" />
              View source on GitHub
            </a>
          )}
          <Section title="Why">
            <p className="text-sm leading-6 text-fg-muted">
              <span className="font-medium text-fg">Root cause: </span>
              {issue.rootCause}
            </p>
            <p className="text-sm leading-6 text-fg-muted">
              <span className="font-medium text-fg">In this code: </span>
              {issue.causeAnalysis}
            </p>
            <p className="text-sm leading-6 text-fg-muted">
              <span className="font-medium text-fg">Impact: </span>
              {issue.impact}
            </p>
          </Section>

          <Section title="How to fix">
            <ol className="list-decimal pl-5 space-y-1 text-sm leading-6 text-fg-muted">
              {issue.fixSteps.map((step, i) => (
                <li key={i}>{step}</li>
              ))}
            </ol>
          </Section>

          <Section title="Code">
            <CodeDiff
              current={issue.currentCode}
              suggested={issue.suggestedCode}
              startLine={issue.lineStart}
            />
          </Section>
        </div>
      )}
    </article>
  );
}

function Section({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex flex-col gap-2">
      <h4 className="text-[10px] font-semibold uppercase tracking-wider text-fg-subtle">
        {title}
      </h4>
      {children}
    </div>
  );
}
