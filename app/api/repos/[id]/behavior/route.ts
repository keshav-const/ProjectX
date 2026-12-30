import type { NextRequest } from "next/server";
import { isValidObjectId } from "mongoose";
import { auth } from "@/auth";
import { hostedAcceptance } from "@/lib/authIdentity";
import { githubAccessToken } from "@/lib/githubSession";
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
import { computeOwnership, type DirOwnership } from "@/lib/ownership";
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
  ownership: DirOwnership[];
}

export async function GET(
  req: NextRequest,
  ctx: { params: Promise<{ id: string }> },
) {
  const force = new URL(req.url).searchParams.get("force") === "1";
  const session = await auth();
  if (!session?.user?.id) {
    return Response.json({ error: "Not authenticated." }, { status: 401 });
  }
  if (hostedAcceptance()) {
    return Response.json({ error: "Model review is disabled in hosted acceptance." }, { status: 403 });
  }
  const { id } = await ctx.params;
  if (!isValidObjectId(id)) {
    return Response.json({ error: "Invalid repo id" }, { status: 400 });
  }

  const accessToken = await githubAccessToken(req, session.user.id);
  if (!accessToken) {
    return Response.json({ error: "GitHub session expired; sign in again." }, { status: 401 });
  }
  const ghAuth: GitHubAuth = { accessToken };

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
      !force &&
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
    type ContribResult = {
      report: ContributorReport;
      details: CommitDetail[];
      authorLabel: string;
      avatarUrl: string | null;
    };
    const contributorPromises: Promise<ContribResult>[] = selected.map(
      (b, i) => {
        const metrics = computeBehaviorMetrics(b.commits);
        const share = b.commits.length / commits.length;
        const label = b.authorLogin ?? b.authorName ?? "unknown";
        const sample = b.commits.slice(0, DIFF_SAMPLE_SIZE);
        const diffPromise = Promise.all(
          sample.map((c) =>
            fetchCommitDetail(ref, c.sha, ghAuth).catch(() => null),
          ),
        ).then(
          (
            details,
          ): { details: CommitDetail[]; codeMetrics: CodeWritingMetrics | null } => {
            const ok = details.filter((d): d is CommitDetail => d !== null);
            return {
              details: ok,
              codeMetrics: ok.length === 0 ? null : computeCodeWritingMetrics(ok),
            };
          },
        );

        return diffPromise.then(({ details, codeMetrics }) =>
          analyzeBehavior(
            metrics,
            {
              authorLabel: label,
              commitShareInRepo: share,
              contributorRank: i + 1,
              totalContributors: selected.length,
            },
            codeMetrics ?? undefined,
          ).then((analysis): ContribResult => ({
            report: {
              authorKey: b.authorKey,
              authorLogin: b.authorLogin,
              authorName: b.authorName,
              avatarUrl: b.avatarUrl,
              commitCount: b.commits.length,
              metrics,
              codeMetrics,
              analysis,
            },
            details,
            authorLabel: label,
            avatarUrl: b.avatarUrl,
          })),
        );
      },
    );

    const [aggregateAnalysis, contribResults] = await Promise.all([
      aggregatePromise,
      Promise.all(contributorPromises),
    ]);

    // Build ownership across all fetched details, attributing each commit to
    // the contributor's authorLabel (login || name || "unknown").
    const ownership = computeOwnership(
      contribResults.flatMap((r) =>
        r.details.map((d) => ({
          detail: d,
          author: r.authorLabel,
          avatarUrl: r.avatarUrl,
        })),
      ),
    );

    const report: RepoBehaviorReport = {
      totalCommits: commits.length,
      totalContributors: buckets.length,
      qualifyingContributors: selected.length,
      aggregate: {
        metrics: aggregateMetrics,
        analysis: aggregateAnalysis,
      },
      contributors: contribResults.map((r) => r.report),
      ownership,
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
