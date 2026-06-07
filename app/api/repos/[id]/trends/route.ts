import type { NextRequest } from "next/server";
import { isValidObjectId } from "mongoose";
import { auth } from "@/auth";
import { connectMongo } from "@/lib/mongo";
import { Repo } from "@/models/Repo";
import { Analysis } from "@/models/Analysis";
import { computeDelta, computeIssueDiff } from "@/lib/diff";

export const runtime = "nodejs";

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

  try {
    await connectMongo();
    const repo = await Repo.findOne({ _id: id, userId: session.user.id }).lean();
    if (!repo) {
      return Response.json({ error: "Repo not found" }, { status: 404 });
    }

    // Fetch oldest → newest for chart; full docs so we can diff the last two.
    // Trends are full-repo timeseries. Diff-only analyses are excluded so they
    // don't pollute the chart with non-comparable scores.
    const analyses = await Analysis.find({
      repoId: repo._id,
      $or: [{ analysisType: "full" }, { analysisType: { $exists: false } }],
    })
      .sort({ createdAt: 1 })
      .lean();

    const timeseries = analyses.map((a) => ({
      id: a._id.toString(),
      createdAt: a.createdAt,
      scores: a.scores,
      issueCount: a.issues.length,
    }));

    let delta = null;
    let issueDiff = null;
    if (analyses.length >= 2) {
      const previous = analyses[analyses.length - 2];
      const current = analyses[analyses.length - 1];
      delta = computeDelta(current.scores, previous.scores);
      issueDiff = computeIssueDiff(current.issues, previous.issues);
    }

    return Response.json({
      repo: {
        id: repo._id.toString(),
        githubUrl: repo.githubUrl,
        owner: repo.owner,
        repoName: repo.repoName,
      },
      timeseries,
      delta,
      issueDiff,
    });
  } catch (err) {
    const msg = err instanceof Error ? err.message : "Unknown error";
    return Response.json({ error: msg }, { status: 500 });
  }
}
