// Thin GitHub REST API wrapper for Phase 2. Public repos only.
// Uses the optional GITHUB_TOKEN to raise the rate limit from 60/hr to 5000/hr.

import { ALL_REVIEWABLE_EXTENSIONS, isTestFile } from "@/lib/languages";

const GITHUB_API = "https://api.github.com";

// Skip noisy / generated / config / vendored paths. Test/spec patterns live in
// lib/languages.ts (per-language) — checked separately.
const SKIP_PATH_PATTERNS = [
  /(^|\/)node_modules\//,
  /(^|\/)\.next\//,
  /(^|\/)dist\//,
  /(^|\/)build\//,
  /(^|\/)target\//, // rust / java build dirs
  /(^|\/)vendor\//, // go / php
  /(^|\/)\.venv\//, /(^|\/)venv\//, /(^|\/)__pycache__\//, // python
  /(^|\/)coverage\//,
  /(^|\/)\.git\//,
  /\.d\.ts$/,
  /\.config\.[jt]s$/,
  /\.min\.js$/,
  /\.min\.css$/,
  /(^|\/)tests?\//,
  /(^|\/)__tests?__\//,
  /(^|\/)spec\//,
];

const MAX_FILE_BYTES = 200_000; // 200KB cap. Files this big get chunked; even bigger we skip.

export interface RepoRef {
  owner: string;
  repo: string;
}

export interface RepoFile {
  path: string;
  size: number;
}

export class GitHubError extends Error {
  constructor(message: string, public status?: number) {
    super(message);
    this.name = "GitHubError";
  }
}

export interface GitHubAuth {
  accessToken?: string;
}

function authHeaders(auth: GitHubAuth): HeadersInit {
  const headers: Record<string, string> = {
    Accept: "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
  };
  // Priority: per-request user token > env PAT > env TOKEN > anonymous.
  const token =
    auth.accessToken ?? process.env.GITHUB_PAT ?? process.env.GITHUB_TOKEN;
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  return headers;
}

async function gh<T>(path: string, auth: GitHubAuth = {}): Promise<T> {
  const res = await fetch(`${GITHUB_API}${path}`, {
    headers: authHeaders(auth),
    cache: "no-store",
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new GitHubError(
      `GitHub API ${res.status} ${res.statusText} for ${path}: ${text.slice(0, 200)}`,
      res.status,
    );
  }
  return res.json() as Promise<T>;
}

// Accept any of:
//   https://github.com/owner/repo
//   https://github.com/owner/repo.git
//   https://github.com/owner/repo/tree/main
//   github.com/owner/repo
//   owner/repo
export function parseRepoUrl(input: string): RepoRef {
  const trimmed = input.trim().replace(/\.git$/, "");
  const m = trimmed.match(
    /^(?:https?:\/\/)?(?:www\.)?github\.com\/([^/\s]+)\/([^/\s]+?)(?:\/.*)?$/,
  );
  if (m) return { owner: m[1], repo: m[2] };
  const shortMatch = trimmed.match(/^([^/\s]+)\/([^/\s]+)$/);
  if (shortMatch) return { owner: shortMatch[1], repo: shortMatch[2] };
  throw new GitHubError(`Could not parse repo URL: ${input}`);
}

interface RepoMeta {
  default_branch: string;
  private: boolean;
  owner: { login: string };
  permissions?: {
    admin?: boolean;
    maintain?: boolean;
    push?: boolean;
    triage?: boolean;
    pull?: boolean;
  };
}

export interface RepoAccess {
  defaultBranch: string;
  isPrivate: boolean;
  ownerLogin: string;
  permissions: {
    admin: boolean;
    maintain: boolean;
    push: boolean;
    triage: boolean;
    pull: boolean;
  };
}

// Fetch repo metadata once; downstream code (listFiles, behavior) reuses this
// so we don't re-hit the same endpoint twice per analysis.
export async function checkRepoAccess(
  ref: RepoRef,
  auth: GitHubAuth = {},
): Promise<RepoAccess> {
  const meta = await gh<RepoMeta>(`/repos/${ref.owner}/${ref.repo}`, auth);
  const p = meta.permissions ?? {};
  return {
    defaultBranch: meta.default_branch,
    isPrivate: meta.private,
    ownerLogin: meta.owner.login,
    permissions: {
      admin: !!p.admin,
      maintain: !!p.maintain,
      push: !!p.push,
      triage: !!p.triage,
      pull: !!p.pull,
    },
  };
}

// Auth rule (matches plan): owner, or any user with admin/push permission.
// Anyone with only pull/triage/maintain is rejected.
export function isAuthorizedToAnalyze(
  access: RepoAccess,
  sessionGithubLogin: string | undefined,
): { ok: boolean; reason?: string } {
  if (
    sessionGithubLogin &&
    sessionGithubLogin.toLowerCase() === access.ownerLogin.toLowerCase()
  ) {
    return { ok: true };
  }
  if (access.permissions.admin || access.permissions.push) {
    return { ok: true };
  }
  const granted =
    Object.entries(access.permissions)
      .filter(([, v]) => v)
      .map(([k]) => k)
      .join(", ") || "none";
  return {
    ok: false,
    reason: `You have ${granted} access on ${access.ownerLogin}/${ref(access)}. Owner or push/admin required.`,
  };
}

// Helper for the message above — composes "owner/repo" from access (we don't have
// the original RepoRef here, only ownerLogin). Kept small + local.
function ref(_access: RepoAccess): string {
  return "this repo";
}

interface TreeEntry {
  path: string;
  type: "blob" | "tree" | "commit";
  size?: number;
  sha: string;
}

interface TreeResponse {
  tree: TreeEntry[];
  truncated: boolean;
}

function isReviewable(path: string, size?: number): boolean {
  if (!ALL_REVIEWABLE_EXTENSIONS.some((ext) => path.endsWith(ext))) return false;
  if (SKIP_PATH_PATTERNS.some((re) => re.test(path))) return false;
  if (isTestFile(path)) return false;
  if (size !== undefined && size > MAX_FILE_BYTES) return false;
  return true;
}

interface BranchListEntry {
  name: string;
  commit: { sha: string };
}

// Resolve a branch that actually has commits. GitHub's repo metadata reports
// default_branch from settings, but that branch can be empty (e.g., default is
// "main" but commits live on "master" or a feature branch). When the tree
// endpoint returns 409 "Git Repository is empty.", fall back to scanning the
// branch list and pick the first branch with a tree.
async function resolveTree(
  ref: RepoRef,
  preferredBranch: string,
  auth: GitHubAuth,
): Promise<{ tree: TreeResponse; branch: string }> {
  try {
    const tree = await gh<TreeResponse>(
      `/repos/${ref.owner}/${ref.repo}/git/trees/${preferredBranch}?recursive=1`,
      auth,
    );
    return { tree, branch: preferredBranch };
  } catch (err) {
    const isEmpty =
      err instanceof GitHubError &&
      err.status === 409 &&
      /empty/i.test(err.message);
    if (!isEmpty) throw err;
  }
  // Fallback: enumerate branches, try each until one yields a tree.
  const branches = await gh<BranchListEntry[]>(
    `/repos/${ref.owner}/${ref.repo}/branches?per_page=100`,
    auth,
  );
  for (const b of branches) {
    if (b.name === preferredBranch) continue;
    try {
      const tree = await gh<TreeResponse>(
        `/repos/${ref.owner}/${ref.repo}/git/trees/${b.commit.sha}?recursive=1`,
        auth,
      );
      return { tree, branch: b.name };
    } catch {
      // try next branch
    }
  }
  throw new GitHubError(
    `Repo ${ref.owner}/${ref.repo} has no non-empty branches.`,
    409,
  );
}

export async function listFiles(
  ref: RepoRef,
  limit = 10,
  auth: GitHubAuth = {},
  precomputedAccess?: RepoAccess,
): Promise<{ files: RepoFile[]; defaultBranch: string; truncated: boolean }> {
  const access =
    precomputedAccess ?? (await checkRepoAccess(ref, auth));
  const { tree, branch } = await resolveTree(
    ref,
    access.defaultBranch,
    auth,
  );

  const files: RepoFile[] = tree.tree
    .filter((e) => e.type === "blob" && isReviewable(e.path, e.size))
    .map((e) => ({ path: e.path, size: e.size ?? 0 }))
    .sort((a, b) => a.path.localeCompare(b.path))
    .slice(0, limit);

  return {
    files,
    defaultBranch: branch,
    truncated: tree.truncated,
  };
}

interface BlobResponse {
  content: string; // base64
  encoding: "base64";
}

export async function getFileContent(
  ref: RepoRef,
  path: string,
  branch: string,
  auth: GitHubAuth = {},
): Promise<string> {
  const data = await gh<BlobResponse>(
    `/repos/${ref.owner}/${ref.repo}/contents/${encodeURIComponent(path)}?ref=${encodeURIComponent(branch)}`,
    auth,
  );
  if (data.encoding !== "base64") {
    throw new GitHubError(`Unexpected encoding ${data.encoding} for ${path}`);
  }
  return Buffer.from(data.content, "base64").toString("utf8");
}

// Commits — used by Phase 8 behavior analyzer. Pulls message + date + author
// only (no stats per commit, to keep API budget reasonable).

export interface CommitMeta {
  sha: string;
  message: string;
  authorDate: string; // ISO 8601 from committer
  authorLogin: string | null;
  authorName: string | null;
  authorAvatarUrl: string | null;
}

interface GitHubCommitResponse {
  sha: string;
  commit: {
    message: string;
    author: { name: string; date: string } | null;
    committer: { name: string; date: string } | null;
  };
  author: { login: string; avatar_url: string } | null;
}

export async function fetchCommits(
  ref: RepoRef,
  auth: GitHubAuth = {},
  maxCommits = 200,
): Promise<CommitMeta[]> {
  const perPage = 100;
  const pages = Math.ceil(maxCommits / perPage);
  const out: CommitMeta[] = [];
  for (let page = 1; page <= pages; page++) {
    const data = await gh<GitHubCommitResponse[]>(
      `/repos/${ref.owner}/${ref.repo}/commits?per_page=${perPage}&page=${page}`,
      auth,
    );
    for (const c of data) {
      out.push({
        sha: c.sha,
        message: c.commit.message,
        authorDate:
          c.commit.author?.date ?? c.commit.committer?.date ?? new Date().toISOString(),
        authorLogin: c.author?.login ?? null,
        authorName: c.commit.author?.name ?? null,
        authorAvatarUrl: c.author?.avatar_url ?? null,
      });
    }
    if (data.length < perPage) break; // no more pages
  }
  return out.slice(0, maxCommits);
}

// Compare two refs (base...head). Used by diff-only analysis. Returns the file
// list and per-file patch + sha. Each `files[].sha` points to the blob at HEAD;
// downstream code fetches its content via getFileContent(headSha) when needed.
export interface CompareResult {
  baseCommit: { sha: string; message: string };
  headCommit: { sha: string; message: string };
  status: string; // ahead, behind, diverged, identical
  aheadBy: number;
  behindBy: number;
  files: {
    filename: string;
    sha: string; // blob sha at head
    status: string; // added, modified, removed, renamed
    additions: number;
    deletions: number;
    patch?: string;
  }[];
}

interface GitHubCompareResponse {
  status: string;
  ahead_by: number;
  behind_by: number;
  base_commit: { sha: string; commit: { message: string } };
  merge_base_commit: { sha: string };
  commits: Array<{ sha: string; commit: { message: string } }>;
  files?: Array<{
    sha: string;
    filename: string;
    status: string;
    additions: number;
    deletions: number;
    patch?: string;
  }>;
}

export async function fetchCompare(
  ref: RepoRef,
  base: string,
  head: string,
  auth: GitHubAuth = {},
): Promise<CompareResult> {
  const data = await gh<GitHubCompareResponse>(
    `/repos/${ref.owner}/${ref.repo}/compare/${encodeURIComponent(base)}...${encodeURIComponent(head)}`,
    auth,
  );
  const headCommitObj = data.commits[data.commits.length - 1];
  return {
    baseCommit: {
      sha: data.base_commit.sha,
      message: data.base_commit.commit.message,
    },
    headCommit: {
      sha: headCommitObj?.sha ?? data.base_commit.sha,
      message: headCommitObj?.commit.message ?? "",
    },
    status: data.status,
    aheadBy: data.ahead_by,
    behindBy: data.behind_by,
    files: (data.files ?? []).map((f) => ({
      filename: f.filename,
      sha: f.sha,
      status: f.status,
      additions: f.additions,
      deletions: f.deletions,
      patch: f.patch,
    })),
  };
}

// Fetch single commit detail with files[].patch — used for code-writing behavior.
export interface CommitDetail {
  sha: string;
  message: string;
  authorDate: string;
  authorLogin: string | null;
  stats: { additions: number; deletions: number; total: number };
  files: {
    filename: string;
    status: string;
    additions: number;
    deletions: number;
    patch?: string; // unified diff; may be absent for very large files
  }[];
}

interface GitHubCommitDetailResponse {
  sha: string;
  commit: { message: string; author: { date: string } | null };
  author: { login: string } | null;
  stats: { additions: number; deletions: number; total: number };
  files?: {
    filename: string;
    status: string;
    additions: number;
    deletions: number;
    patch?: string;
  }[];
}

export async function fetchCommitDetail(
  ref: RepoRef,
  sha: string,
  auth: GitHubAuth = {},
): Promise<CommitDetail> {
  const data = await gh<GitHubCommitDetailResponse>(
    `/repos/${ref.owner}/${ref.repo}/commits/${sha}`,
    auth,
  );
  return {
    sha: data.sha,
    message: data.commit.message,
    authorDate: data.commit.author?.date ?? new Date().toISOString(),
    authorLogin: data.author?.login ?? null,
    stats: data.stats,
    files: data.files ?? [],
  };
}

// List the authenticated user's own repos (public + private if scope allows).
// Used by /api/my-repos for the repo picker.
export interface UserRepo {
  fullName: string;
  name: string;
  owner: string;
  private: boolean;
  defaultBranch: string;
  description: string | null;
  pushedAt: string | null;
}

interface GitHubUserRepoResponse {
  full_name: string;
  name: string;
  owner: { login: string };
  private: boolean;
  default_branch: string;
  description: string | null;
  pushed_at: string | null;
}

export async function listMyRepos(
  auth: GitHubAuth,
  perPage = 50,
): Promise<UserRepo[]> {
  if (!auth.accessToken) {
    throw new GitHubError("listMyRepos requires an authenticated user token");
  }
  const data = await gh<GitHubUserRepoResponse[]>(
    `/user/repos?sort=pushed&per_page=${perPage}`,
    auth,
  );
  return data.map((r) => ({
    fullName: r.full_name,
    name: r.name,
    owner: r.owner.login,
    private: r.private,
    defaultBranch: r.default_branch,
    description: r.description,
    pushedAt: r.pushed_at,
  }));
}
