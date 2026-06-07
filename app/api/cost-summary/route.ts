import { auth } from "@/auth";
import { connectMongo } from "@/lib/mongo";
import { Repo } from "@/models/Repo";
import { Analysis } from "@/models/Analysis";

export const runtime = "nodejs";

// Pricing per 1M tokens for gpt-4o-mini (default). Cached prompt at 50% off.
const INPUT_PER_1M = 0.15;
const OUTPUT_PER_1M = 0.6;

function usdFor(usage: {
  prompt: number;
  completion: number;
  cachedPrompt: number;
}): number {
  const cached = usage.cachedPrompt * (INPUT_PER_1M / 2 / 1_000_000);
  const uncached =
    (usage.prompt - usage.cachedPrompt) * (INPUT_PER_1M / 1_000_000);
  const output = usage.completion * (OUTPUT_PER_1M / 1_000_000);
  return cached + uncached + output;
}

interface AnalysisLean {
  _id: { toString(): string };
  repoId: { toString(): string };
  createdAt: Date;
  tokenUsage?: {
    prompt?: number;
    completion?: number;
    cachedPrompt?: number;
    total?: number;
  } | null;
}

import type { Types } from "mongoose";

interface RepoLean {
  _id: Types.ObjectId;
  owner: string;
  repoName: string;
}

export async function GET() {
  const session = await auth();
  if (!session?.user?.id) {
    return Response.json({ error: "Not authenticated." }, { status: 401 });
  }

  try {
    await connectMongo();
    const repos = (await Repo.find({ userId: session.user.id })
      .select("_id owner repoName")
      .lean()) as RepoLean[];
    if (repos.length === 0) {
      return Response.json({
        totalUsd: 0,
        totalTokens: 0,
        analysisCount: 0,
        byDay: [],
        byRepo: [],
      });
    }
    const repoIds = repos.map((r) => r._id);
    const repoMap = new Map(
      repos.map((r) => [r._id.toString(), `${r.owner}/${r.repoName}`]),
    );

    const analyses = (await Analysis.find({ repoId: { $in: repoIds } })
      .select("_id repoId createdAt tokenUsage")
      .sort({ createdAt: 1 })
      .lean()) as AnalysisLean[];

    let totalUsd = 0;
    let totalTokens = 0;
    const byDayMap = new Map<string, { usd: number; analyses: number }>();
    const byRepoMap = new Map<
      string,
      { repo: string; usd: number; tokens: number; analyses: number }
    >();

    for (const a of analyses) {
      const usage = a.tokenUsage;
      if (!usage) continue;
      const u = {
        prompt: usage.prompt ?? 0,
        completion: usage.completion ?? 0,
        cachedPrompt: usage.cachedPrompt ?? 0,
      };
      const usd = usdFor(u);
      totalUsd += usd;
      totalTokens += usage.total ?? u.prompt + u.completion;

      const dayKey = new Date(a.createdAt).toISOString().slice(0, 10);
      const dayBucket = byDayMap.get(dayKey) ?? { usd: 0, analyses: 0 };
      dayBucket.usd += usd;
      dayBucket.analyses += 1;
      byDayMap.set(dayKey, dayBucket);

      const repoKey = a.repoId.toString();
      const repoLabel = repoMap.get(repoKey) ?? "unknown";
      const repoBucket = byRepoMap.get(repoKey) ?? {
        repo: repoLabel,
        usd: 0,
        tokens: 0,
        analyses: 0,
      };
      repoBucket.usd += usd;
      repoBucket.tokens += usage.total ?? u.prompt + u.completion;
      repoBucket.analyses += 1;
      byRepoMap.set(repoKey, repoBucket);
    }

    const byDay = [...byDayMap.entries()]
      .sort(([a], [b]) => (a < b ? -1 : 1))
      .map(([date, v]) => ({ date, usd: v.usd, analyses: v.analyses }));
    const byRepo = [...byRepoMap.values()].sort((a, b) => b.usd - a.usd);

    return Response.json({
      totalUsd,
      totalTokens,
      analysisCount: analyses.length,
      byDay,
      byRepo,
    });
  } catch (err) {
    const msg = err instanceof Error ? err.message : "Unknown error";
    return Response.json({ error: msg }, { status: 500 });
  }
}
