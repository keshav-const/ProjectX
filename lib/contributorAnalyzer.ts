import type { CommitMeta } from "@/lib/github";

export interface ContributorBucket {
  authorKey: string; // login || name || "unknown"
  authorLogin: string | null;
  authorName: string | null;
  avatarUrl: string | null;
  commits: CommitMeta[];
}

// Author identity: prefer login (stable, GitHub-unique). Fall back to name.
// Same login = same person even if name changed mid-repo.
function authorKeyOf(c: CommitMeta): string {
  return (
    c.authorLogin?.toLowerCase() ??
    c.authorName?.toLowerCase() ??
    "unknown"
  );
}

export function groupByAuthor(commits: CommitMeta[]): ContributorBucket[] {
  const buckets = new Map<string, ContributorBucket>();
  for (const c of commits) {
    const key = authorKeyOf(c);
    let b = buckets.get(key);
    if (!b) {
      b = {
        authorKey: key,
        authorLogin: c.authorLogin,
        authorName: c.authorName,
        avatarUrl: c.authorAvatarUrl,
        commits: [],
      };
      buckets.set(key, b);
    }
    b.commits.push(c);
    // Capture first non-null avatar/login/name we see for this bucket.
    if (!b.avatarUrl && c.authorAvatarUrl) b.avatarUrl = c.authorAvatarUrl;
    if (!b.authorLogin && c.authorLogin) b.authorLogin = c.authorLogin;
    if (!b.authorName && c.authorName) b.authorName = c.authorName;
  }
  return [...buckets.values()];
}

export function selectContributors(
  buckets: ContributorBucket[],
  minCommits = 5,
): ContributorBucket[] {
  return buckets
    .filter((b) => b.commits.length >= minCommits)
    .sort((a, b) => b.commits.length - a.commits.length);
}
