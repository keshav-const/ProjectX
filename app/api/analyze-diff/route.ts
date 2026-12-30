import {
  parseRepoUrl,
  getFileContent,
  fetchCompare,
  checkRepoAccess,
  isAuthorizedToAnalyze,
  GitHubError,
  type GitHubAuth,
} from "@/lib/github";
import { ALL_REVIEWABLE_EXTENSIONS, isTestFile } from "@/lib/languages";
import { runOrchestrator, type FileAgentRun, type RepoAnalysisResult } from "@/lib/orchestrator";
import type { Issue } from "@/lib/schemas/issue";
import { IncompleteReviewError, type OverallScores } from "@/lib/scoring";
import type { TokenUsage } from "@/lib/openai";
import { connectMongo } from "@/lib/mongo";
import { Repo } from "@/models/Repo";
import { Analysis } from "@/models/Analysis";
import { auth } from "@/auth";
import { hostedAcceptance } from "@/lib/authIdentity";
import { githubAccessToken } from "@/lib/githubSession";

export const runtime = "nodejs";
export const maxDuration = 300;

const FILE_LIMIT = Number(process.env.DIFF_FILE_LIMIT ?? 30);

export interface AnalyzeDiffResponse {
  repoUrl: string;
  owner: string;
  repo: string;
  baseLabel: string;
  headLabel: string;
  baseSha: string;
  headSha: string;
  aheadBy: number;
  behindBy: number;
  filesAnalyzed: { path: string; size: number }[];
  filesSkipped: { path: string; reason: string }[];
  scores: OverallScores;
  issues: Issue[];
  perFileRuns: FileAgentRun[];
  tokenUsage: TokenUsage;
  analysisId: string | null;
  repoId: string | null;
  persistedError: string | null;
}

function isReviewablePath(path: string): boolean {
  if (!ALL_REVIEWABLE_EXTENSIONS.some((ext) => path.endsWith(ext))) return false;
  if (isTestFile(path)) return false;
  return true;
}

export async function POST(request: Request) {
  const session = await auth();
  if (!session?.user?.id) {
    return Response.json({ error: "Not authenticated." }, { status: 401 });
  }
  if (hostedAcceptance()) {
    return Response.json({ error: "Model review is disabled in hosted acceptance." }, { status: 403 });
  }
  const userId = session.user.id;
  const accessToken = await githubAccessToken(request, session.user.id);
  if (!accessToken) {
    return Response.json({ error: "GitHub session expired; sign in again." }, { status: 401 });
  }
  const ghAuth: GitHubAuth = { accessToken };

  let body: { repoUrl?: string; base?: string; head?: string };
  try {
    body = await request.json();
  } catch {
    return Response.json({ error: "Invalid JSON body" }, { status: 400 });
  }

  const repoUrl = body.repoUrl?.trim();
  const baseLabel = body.base?.trim();
  const headLabel = body.head?.trim();
  if (!repoUrl || !baseLabel || !headLabel) {
    return Response.json(
      { error: "Missing repoUrl, base, or head." },
      { status: 400 },
    );
  }
  if (!process.env.OPENAI_API_KEY) {
    return Response.json(
      { error: "OPENAI_API_KEY is not configured." },
      { status: 500 },
    );
  }

  let ref;
  try {
    ref = parseRepoUrl(repoUrl);
  } catch (err) {
    return Response.json(
      { error: err instanceof Error ? err.message : "Invalid repo URL" },
      { status: 400 },
    );
  }

  // Permission gate.
  let access;
  try {
    access = await checkRepoAccess(ref, ghAuth);
  } catch (err) {
    if (err instanceof GitHubError) {
      return Response.json(
        { error: err.message },
        { status: err.status ?? 502 },
      );
    }
    throw err;
  }
  const sessionLogin = (session.user as { githubLogin?: string }).githubLogin;
  const gate = isAuthorizedToAnalyze(access, sessionLogin);
  if (!gate.ok) {
    return Response.json(
      { error: gate.reason ?? "Not authorized." },
      { status: 403 },
    );
  }

  // Fetch compare.
  let compare;
  try {
    compare = await fetchCompare(ref, baseLabel, headLabel, ghAuth);
  } catch (err) {
    if (err instanceof GitHubError) {
      return Response.json(
        { error: err.message },
        { status: err.status ?? 502 },
      );
    }
    throw err;
  }

  if (compare.files.length === 0) {
    return Response.json(
      { error: "No file differences between base and head." },
      { status: 422 },
    );
  }

  // Filter to reviewable files, drop removed (no content to analyze).
  const reviewable = compare.files
    .filter((f) => f.status !== "removed" && isReviewablePath(f.filename))
    .slice(0, FILE_LIMIT);

  if (reviewable.length === 0) {
    return Response.json(
      {
        error:
          "Diff has no reviewable source files (only removed, tests, or unsupported types).",
      },
      { status: 422 },
    );
  }

  const filesSkipped: { path: string; reason: string }[] = [];
  const fileContents = await Promise.all(
    reviewable.map(async (f) => {
      try {
        const content = await getFileContent(
          ref,
          f.filename,
          compare.headCommit.sha,
          ghAuth,
        );
        return {
          file: { path: f.filename, size: content.length },
          content,
        };
      } catch (err) {
        filesSkipped.push({
          path: f.filename,
          reason: err instanceof Error ? err.message : "fetch failed",
        });
        return null;
      }
    }),
  );
  const ready = fileContents.filter(
    (x): x is NonNullable<typeof x> => x !== null,
  );
  if (ready.length === 0 || filesSkipped.length > 0) {
    return Response.json(
      { error: "Review incomplete: not all selected source files could be retrieved. No score was published.", filesSkipped },
      { status: 502 },
    );
  }

  let result: RepoAnalysisResult;
  try {
    result = await runOrchestrator(
      ready.map((r) => ({ path: r.file.path, content: r.content })),
    );
  } catch (err) {
    if (err instanceof IncompleteReviewError) {
      return Response.json(
        { error: err.message, coverage: err.coverage },
        { status: 502 },
      );
    }
    throw err;
  }
  const { scores, issues, perFile, tokenUsage } = result;
  const filesAnalyzed = ready.map((r) => r.file);

  // Persist as analysisType=diff. Doesn't pollute the trend chart.
  let analysisId: string | null = null;
  let repoId: string | null = null;
  let persistedError: string | null = null;
  try {
    await connectMongo();
    const repoDoc = await Repo.findOneAndUpdate(
      {
        userId,
        githubUrl: `https://github.com/${ref.owner}/${ref.repo}`,
      },
      {
        $set: {
          userId,
          owner: ref.owner,
          repoName: ref.repo,
          defaultBranch: access.defaultBranch,
          isPrivate: access.isPrivate,
          lastAnalyzedAt: new Date(),
        },
      },
      { upsert: true, new: true },
    );
    const analysisDoc = await Analysis.create({
      repoId: repoDoc._id,
      branch: headLabel,
      analysisType: "diff",
      baseSha: compare.baseCommit.sha,
      headSha: compare.headCommit.sha,
      baseLabel,
      headLabel,
      filesAnalyzed,
      filesSkipped,
      scores,
      issues,
      tokenUsage,
      perFileRuns: perFile.map((p) => ({
        filePath: p.filePath,
        category: p.category,
        chunkLineStart: p.chunkLineStart,
        chunkLineEnd: p.chunkLineEnd,
        score: p.score,
        error: p.error ?? null,
      })),
    });
    repoId = repoDoc._id.toString();
    analysisId = analysisDoc._id.toString();
  } catch (err) {
    persistedError = err instanceof Error ? err.message : "Unknown DB error";
  }

  const response: AnalyzeDiffResponse = {
    repoUrl,
    owner: ref.owner,
    repo: ref.repo,
    baseLabel,
    headLabel,
    baseSha: compare.baseCommit.sha,
    headSha: compare.headCommit.sha,
    aheadBy: compare.aheadBy,
    behindBy: compare.behindBy,
    filesAnalyzed,
    filesSkipped,
    scores,
    issues,
    perFileRuns: perFile,
    tokenUsage,
    analysisId,
    repoId,
    persistedError,
  };

  return Response.json(response);
}
