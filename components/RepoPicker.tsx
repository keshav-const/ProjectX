"use client";

import { useEffect, useMemo, useState } from "react";
import { Search, Lock } from "lucide-react";

interface UserRepo {
  fullName: string;
  name: string;
  owner: string;
  private: boolean;
  defaultBranch: string;
  description: string | null;
  pushedAt: string | null;
}

interface RepoPickerProps {
  onPick: (githubUrl: string) => void;
}

export function RepoPicker({ onPick }: RepoPickerProps) {
  const [repos, setRepos] = useState<UserRepo[] | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (repos !== null || loading) return;
    if (!open) return;
    setLoading(true);
    fetch("/api/my-repos")
      .then((r) => r.json())
      .then((d) => {
        if (d.error) setError(d.error);
        else setRepos(d.repos);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Network error"))
      .finally(() => setLoading(false));
  }, [open, repos, loading]);

  const filtered = useMemo(() => {
    if (!repos) return [];
    const q = query.toLowerCase().trim();
    if (!q) return repos.slice(0, 50);
    return repos
      .filter((r) => r.fullName.toLowerCase().includes(q))
      .slice(0, 50);
  }, [repos, query]);

  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="inline-flex items-center gap-1.5 rounded-md border border-border bg-surface px-3 h-11 text-sm text-fg-muted hover:border-border-hover hover:text-fg transition-colors"
      >
        <Search className="h-3.5 w-3.5" />
        {open ? "Close" : "My repos"}
      </button>

      {open && (
        <div className="absolute z-10 mt-2 left-0 right-0 sm:right-auto sm:w-[28rem] rounded-lg border border-border bg-surface shadow-xl shadow-black/40 flex flex-col max-h-96 overflow-hidden">
          <div className="p-2 border-b border-border">
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search owner/repo"
              className="w-full rounded-md border border-border bg-bg px-2.5 py-1.5 text-sm text-fg placeholder:text-fg-subtle focus:outline-none focus:border-accent"
              autoFocus
            />
          </div>

          {loading && (
            <p className="p-3 text-xs text-fg-subtle">Fetching your repos…</p>
          )}
          {error && (
            <p className="p-3 text-xs text-severity-crit">{error}</p>
          )}
          {!loading && !error && repos && filtered.length === 0 && (
            <p className="p-3 text-xs text-fg-subtle">No match.</p>
          )}

          <ul className="overflow-y-auto">
            {filtered.map((r) => (
              <li key={r.fullName}>
                <button
                  type="button"
                  onClick={() => {
                    onPick(`https://github.com/${r.fullName}`);
                    setOpen(false);
                  }}
                  className="w-full text-left flex flex-col gap-0.5 px-3 py-2 hover:bg-surface-2 border-b border-border/50 transition-colors"
                >
                  <span className="flex items-center gap-2 text-sm text-fg">
                    {r.fullName}
                    {r.private && (
                      <span className="inline-flex items-center gap-0.5 rounded bg-surface-2 px-1.5 py-0.5 text-[10px] uppercase tracking-wider text-fg-muted">
                        <Lock className="h-2.5 w-2.5" />
                        private
                      </span>
                    )}
                  </span>
                  {r.description && (
                    <span className="text-xs text-fg-subtle truncate">
                      {r.description}
                    </span>
                  )}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
