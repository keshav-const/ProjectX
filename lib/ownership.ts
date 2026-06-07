import type { CommitDetail } from "@/lib/github";

// Per-directory ownership: who's been touching what.
// "Churn" = additions + deletions on files in that directory, attributed to the
// commit's author. Higher = more familiar with that area.

export interface DirOwnership {
  path: string; // top-level directory (or "." for repo root files)
  totalChurn: number;
  fileCount: number; // unique files touched
  contributors: {
    author: string; // login || name || "unknown"
    avatarUrl: string | null;
    churn: number;
    share: number; // 0..1, churn / totalChurn
  }[];
  busFactor: number; // smallest N contributors covering >50% churn
}

interface AuthoredCommit {
  detail: CommitDetail;
  author: string;
  avatarUrl: string | null;
}

// Top-level directory: first path segment. Files at root get ".".
function topDir(filePath: string): string {
  const idx = filePath.indexOf("/");
  return idx < 0 ? "." : filePath.slice(0, idx);
}

export function computeOwnership(
  commits: AuthoredCommit[],
): DirOwnership[] {
  // dir -> author -> { churn, files }
  const byDir = new Map<
    string,
    {
      authors: Map<string, { churn: number; avatarUrl: string | null }>;
      files: Set<string>;
    }
  >();

  for (const { detail, author, avatarUrl } of commits) {
    for (const f of detail.files) {
      const dir = topDir(f.filename);
      let bucket = byDir.get(dir);
      if (!bucket) {
        bucket = { authors: new Map(), files: new Set() };
        byDir.set(dir, bucket);
      }
      bucket.files.add(f.filename);
      const churn = f.additions + f.deletions;
      const a = bucket.authors.get(author);
      if (a) {
        a.churn += churn;
        if (!a.avatarUrl && avatarUrl) a.avatarUrl = avatarUrl;
      } else {
        bucket.authors.set(author, { churn, avatarUrl });
      }
    }
  }

  const out: DirOwnership[] = [];
  for (const [path, bucket] of byDir) {
    const totalChurn = [...bucket.authors.values()].reduce(
      (s, a) => s + a.churn,
      0,
    );
    if (totalChurn === 0) continue;
    const contributors = [...bucket.authors.entries()]
      .map(([author, a]) => ({
        author,
        avatarUrl: a.avatarUrl,
        churn: a.churn,
        share: a.churn / totalChurn,
      }))
      .sort((a, b) => b.churn - a.churn);

    // Bus factor: smallest N contributors covering ≥80% of churn. Lower = more
    // knowledge concentrated in fewer people. 1 = single owner risk. 80% is the
    // common cutoff used in OSS-health research (e.g., Avelino et al. 2016).
    let cum = 0;
    let busFactor = 0;
    for (const c of contributors) {
      busFactor++;
      cum += c.share;
      if (cum >= 0.8) break;
    }

    out.push({
      path,
      totalChurn,
      fileCount: bucket.files.size,
      contributors,
      busFactor,
    });
  }

  return out.sort((a, b) => b.totalChurn - a.totalChurn);
}
