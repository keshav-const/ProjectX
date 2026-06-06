import type { NextRequest } from "next/server";
import { isValidObjectId } from "mongoose";
import { auth } from "@/auth";
import { connectMongo } from "@/lib/mongo";
import { Repo } from "@/models/Repo";
import {
  fetchCommits,
  fetchCommitDetail,
  GitHubError,
  checkRepoAccess,
  isAuthorizedToAnalyze,
  type GitHubAuth,
  type CommitDetail,
} from "@/lib/github";
import {
  computeBehaviorMetrics,
  type BehaviorMetrics,
} from "@/lib/behaviorAnalyzer";
import {
  groupByAuthor,
  selectContributors,
} from "@/lib/contributorAnalyzer";
import {
  computeCodeWritingMetrics,
  type CodeWritingMetrics,
} from "@/lib/codeBehavior";
import { analyzeBehavior } from "@/agents/behavior";
import type { BehaviorAnalysis } from "@/lib/schemas/behavior";

export const runtime = "nodejs";
export const maxDuration = 300;

const MAX_COMMITS = Number(process.env.BEHAVIOR_MAX_COMMITS ?? 200);
const MIN_COMMITS_PER_CONTRIBUTOR = 5;
const CACHE_TTL_MS = 24 * 60 * 60 * 1000; // 24h
// Per-contributor diff sample cap. 10 commits × N contributors × 1 GH call each
// is bounded. GH API: 5000/hr for authed users.
const DIFF_SAMPLE_SIZE = 10;

interface ContributorReport {
  authorKey: string;
  authorLogin: string | null;
  authorName: string | null;
  avatarUrl: string | null;
  commitCount: number;
  metrics: BehaviorMetrics;
  codeMetrics: CodeWritingMetrics | null;
  analysis: BehaviorAnalysis;
}

interface RepoBehaviorReport {
  totalCommits: number;
  totalContributors: number;
  qualifyingContributors: number; // those with >= MIN_COMMITS_PER_CONTRIBUTOR
  aggregate: { metrics: BehaviorMetrics; analysis: BehaviorAnalysis };
  contributors: ContributorReport[];
}

export async function GET(
  _req: NextRequest,
  ctx: { params: Promise<{ id: string }> },
) {
  const session = await auth();
  if (!session?.user?.id) {
    return Response.json({ error: "Not authenticated." }, { status: 401 });
  }
  const { id } = await ctx.params;
  if (!isValidObjectId(id)) {
    return Response.json({ error: "Invalid repo id" }, { status: 400 });
  }

  const ghAuth: GitHubAuth = {};
  const tokenFromSession = (session as { githubAccessToken?: string })
    .githubAccessToken;
  if (tokenFromSession) ghAuth.accessToken = tokenFromSession;

  try {
    await connectMongo();
    const repoDoc = await Repo.findOne({
      _id: id,
      userId: session.user.id,
    });
    if (!repoDoc) {
      return Response.json({ error: "Repo not found" }, { status: 404 });
    }

    // Permission gate.
    const ref = { owner: repoDoc.owner, repo: repoDoc.repoName };
    const access = await checkRepoAccess(ref, ghAuth);
    const sessionLogin = (session.user as { githubLogin?: string }).githubLogin;
    const gate = isAuthorizedToAnalyze(access, sessionLogin);
    if (!gate.ok) {
      return Response.json(
        {
          error:
            gate.reason ??
            "You don't have owner/admin/push access on this repo.",
          permissions: access.permissions,
          ownerLogin: access.ownerLogin,
          isPrivate: access.isPrivate,
        },
        { status: 403 },
      );
    }

    const commits = await fetchCommits(ref, ghAuth, MAX_COMMITS);
    if (commits.length === 0) {
      return Response.json({
        repo: repoSummary(repoDoc),
        report: null,
        note: "No commits found.",
        cached: false,
      });
    }
    const latestSha = commits[0].sha;

    // Cache hit: same head sha AND not stale.
    const cache = repoDoc.behaviorCache;
    if (
      cache &&
      cache.latestSha === latestSha &&
      Date.now() - new Date(cache.generatedAt).getTime() < CACHE_TTL_MS
    ) {
      return Response.json({
        repo: repoSummary(repoDoc),
        report: cache.report as RepoBehaviorReport,
        cached: true,
        cachedAt: cache.generatedAt,
      });
    }

    // Build aggregate + per-contributor reports in parallel (gated by pLimit).
    const aggregateMetrics = computeBehaviorMetrics(commits);
    const buckets = groupByAuthor(commits);
    const selected = selectContributors(buckets, MIN_COMMITS_PER_CONTRIBUTOR);

    const aggregatePromise = analyzeBehavior(aggregateMetrics);
    const contributorPromises = selected.map((b, i) => {
      const metrics = computeBehaviorMetrics(b.commits);
      const share = b.commits.length / commits.length;
      const label = b.authorLogin ?? b.authorName ?? "unknown";
      // Sample up to DIFF_SAMPLE_SIZE most recent commits, fetch diffs, derive
      // code-writing metrics. Errors swallowed per commit so one bad fetch
      // doesn't lose the whole contributor.
      const sample = b.commits.slice(0, DIFF_SAMPLE_SIZE);
      const diffPromise = Promise.all(
        sample.map((c) =>
          fetchCommitDetail(ref, c.sha, ghAuth).catch(() => null),
        ),
      ).then((details): CodeWritingMetrics | null => {
        const ok = details.filter((d): d is CommitDetail => d !== null);
        if (ok.length === 0) return null;
        return computeCodeWritingMetrics(ok);
      });

      return diffPromise.then((codeMetrics) =>
        analyzeBehavior(
          metrics,
          {
            authorLabel: label,
            commitShareInRepo: share,
            contributorRank: i + 1,
            totalContributors: selected.length,
          },
          codeMetrics ?? undefined,
        ).then(
          (analysis): ContributorReport => ({
            authorKey: b.authorKey,
            authorLogin: b.authorLogin,
            authorName: b.authorName,
            avatarUrl: b.avatarUrl,
            commitCount: b.commits.length,
            metrics,
            codeMetrics,
            analysis,
          }),
        ),
      );
    });

    const [aggregateAnalysis, contributorReports] = await Promise.all([
      aggregatePromise,
      Promise.all(contributorPromises),
    ]);

    const report: RepoBehaviorReport = {
      totalCommits: commits.length,
      totalContributors: buckets.length,
      qualifyingContributors: selected.length,
      aggregate: {
        metrics: aggregateMetrics,
        analysis: aggregateAnalysis,
      },
      contributors: contributorReports,
    };

    // Persist cache (fire-and-forget after the response would be better, but
    // dev simplicity wins).
    repoDoc.behaviorCache = {
      generatedAt: new Date(),
      latestSha,
      contributorCount: selected.length,
      report,
    };
    await repoDoc.save();

    return Response.json({
      repo: repoSummary(repoDoc),
      report,
      cached: false,
    });
  } catch (err) {
    if (err instanceof GitHubError) {
      return Response.json(
        { error: err.message },
        { status: err.status ?? 502 },
      );
    }
    const msg = err instanceof Error ? err.message : "Unknown error";
    return Response.json({ error: msg }, { status: 500 });
  }
}

function repoSummary(repoDoc: {
  _id: { toString(): string };
  owner: string;
  repoName: string;
}) {
  return {
    id: repoDoc._id.toString(),
    owner: repoDoc.owner,
    repoName: repoDoc.repoName,
  };
}
