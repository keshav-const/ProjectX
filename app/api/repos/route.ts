import { connectMongo } from "@/lib/mongo";
import { Repo } from "@/models/Repo";
import { Analysis } from "@/models/Analysis";
import { auth } from "@/auth";

export const runtime = "nodejs";

export async function GET() {
  const session = await auth();
  if (!session?.user?.id) {
    return Response.json({ error: "Not authenticated." }, { status: 401 });
  }
  try {
    await connectMongo();
    const repos = await Repo.find({ userId: session.user.id })
      .sort({ lastAnalyzedAt: -1 })
      .lean();
    const withCounts = await Promise.all(
      repos.map(async (r) => {
        const count = await Analysis.countDocuments({ repoId: r._id });
        return {
          id: r._id.toString(),
          githubUrl: r.githubUrl,
          owner: r.owner,
          repoName: r.repoName,
          defaultBranch: r.defaultBranch,
          isPrivate: !!r.isPrivate,
          lastAnalyzedAt: r.lastAnalyzedAt,
          analysisCount: count,
        };
      }),
    );
    return Response.json({ repos: withCounts });
  } catch (err) {
    const msg = err instanceof Error ? err.message : "Unknown error";
    return Response.json({ error: msg }, { status: 500 });
  }
}
