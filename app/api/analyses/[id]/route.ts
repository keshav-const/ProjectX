import type { NextRequest } from "next/server";
import { connectMongo } from "@/lib/mongo";
import { Analysis } from "@/models/Analysis";
import { Repo } from "@/models/Repo";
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
    return Response.json({ error: "Invalid analysis id" }, { status: 400 });
  }
  try {
    await connectMongo();
    const analysis = await Analysis.findById(id).lean();
    if (!analysis) {
      return Response.json({ error: "Analysis not found" }, { status: 404 });
    }
    const repo = await Repo.findOne({
      _id: analysis.repoId,
      userId: session.user.id,
    }).lean();
    if (!repo) {
      return Response.json({ error: "Analysis not found" }, { status: 404 });
    }
    return Response.json({
      id: analysis._id.toString(),
      createdAt: analysis.createdAt,
      branch: analysis.branch,
      analysisType: analysis.analysisType ?? "full",
      baseSha: analysis.baseSha ?? null,
      headSha: analysis.headSha ?? null,
      baseLabel: analysis.baseLabel ?? null,
      headLabel: analysis.headLabel ?? null,
      filesAnalyzed: analysis.filesAnalyzed,
      filesSkipped: analysis.filesSkipped,
      scores: analysis.scores,
      issues: analysis.issues,
      tokenUsage: analysis.tokenUsage ?? null,
      repo: {
        id: repo._id.toString(),
        githubUrl: repo.githubUrl,
        owner: repo.owner,
        repoName: repo.repoName,
      },
    });
  } catch (err) {
    const msg = err instanceof Error ? err.message : "Unknown error";
    return Response.json({ error: msg }, { status: 500 });
  }
}
