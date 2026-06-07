import type { NextRequest } from "next/server";
import { connectMongo } from "@/lib/mongo";
import { Repo } from "@/models/Repo";
import { Analysis } from "@/models/Analysis";
import { isValidObjectId } from "mongoose";
import { auth } from "@/auth";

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
    const analyses = await Analysis.find({ repoId: repo._id })
      .sort({ createdAt: -1 })
      .lean();
    return Response.json({
      repo: {
        id: repo._id.toString(),
        githubUrl: repo.githubUrl,
        owner: repo.owner,
        repoName: repo.repoName,
        defaultBranch: repo.defaultBranch,
        lastAnalyzedAt: repo.lastAnalyzedAt,
      },
      analyses: analyses.map((a) => ({
        id: a._id.toString(),
        createdAt: a.createdAt,
        branch: a.branch,
        analysisType: a.analysisType ?? "full",
        baseLabel: a.baseLabel ?? null,
        headLabel: a.headLabel ?? null,
        scores: a.scores,
        issueCount: a.issues.length,
        filesAnalyzedCount: a.filesAnalyzed.length,
        filesSkippedCount: a.filesSkipped.length,
      })),
    });
  } catch (err) {
    const msg = err instanceof Error ? err.message : "Unknown error";
    return Response.json({ error: msg }, { status: 500 });
  }
}
