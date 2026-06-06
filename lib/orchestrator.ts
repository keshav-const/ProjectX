import { ALL_AGENTS, type Agent } from "@/agents";
import type { Issue, IssueCategory } from "@/lib/schemas/issue";
import { computeOverall, type OverallScores } from "@/lib/scoring";
import { chunkFile, type Chunk } from "@/lib/chunker";
import { emptyUsage, type TokenUsage } from "@/lib/openai";

export interface FileAgentRun {
  filePath: string;
  category: IssueCategory;
  chunkLineStart: number;
  chunkLineEnd: number;
  score: number;
  issues: Issue[];
  error?: string;
}

export interface RepoAnalysisResult {
  scores: OverallScores;
  issues: Issue[];
  perFile: FileAgentRun[];
  tokenUsage: TokenUsage;
}

interface FileInput {
  path: string;
  content: string;
}

// Fan every (chunk, agent) pair through Promise.all. The p-limit wrapper inside
// lib/openai.ts gates actual API concurrency, so this can be wide.
//
// Per-agent failure isolated: one failed call doesn't fail the whole analysis.
export async function runOrchestrator(
  files: FileInput[],
  agents: Agent[] = ALL_AGENTS,
): Promise<RepoAnalysisResult> {
  // Flatten files → chunks, remember provenance.
  const chunkJobs: { filePath: string; chunk: Chunk; lineCount: number }[] = [];
  for (const file of files) {
    const chunks = chunkFile(file.content);
    for (const chunk of chunks) {
      chunkJobs.push({
        filePath: file.path,
        chunk,
        lineCount: chunk.lineEnd - chunk.lineStart + 1,
      });
    }
  }

  const tokenUsage = emptyUsage();

  const jobs: Promise<FileAgentRun>[] = [];
  for (const job of chunkJobs) {
    for (const agent of agents) {
      jobs.push(
        agent
          .analyze(
            job.chunk.content,
            job.filePath,
            job.chunk.lineStart,
            tokenUsage,
          )
          .then(
            (r): FileAgentRun => ({
              filePath: job.filePath,
              category: agent.category,
              chunkLineStart: job.chunk.lineStart,
              chunkLineEnd: job.chunk.lineEnd,
              score: r.score,
              issues: r.issues,
            }),
          )
          .catch(
            (err): FileAgentRun => ({
              filePath: job.filePath,
              category: agent.category,
              chunkLineStart: job.chunk.lineStart,
              chunkLineEnd: job.chunk.lineEnd,
              score: 10,
              issues: [],
              error: err instanceof Error ? err.message : "Unknown agent error",
            }),
          ),
      );
    }
  }

  const perFile = await Promise.all(jobs);

  // Aggregate per-category score: line-count-weighted average across chunks.
  // Larger chunks pull the score more — a 400-line file should outweigh a 50-line one.
  const byCategory: Record<IssueCategory, { sum: number; weight: number }> = {
    cleanCode: { sum: 0, weight: 0 },
    performance: { sum: 0, weight: 0 },
    security: { sum: 0, weight: 0 },
    testing: { sum: 0, weight: 0 },
    architecture: { sum: 0, weight: 0 },
  };
  for (const run of perFile) {
    if (run.error) continue;
    const weight = run.chunkLineEnd - run.chunkLineStart + 1;
    byCategory[run.category].sum += run.score * weight;
    byCategory[run.category].weight += weight;
  }

  const weightedAvg = (k: IssueCategory): number => {
    const { sum, weight } = byCategory[k];
    return weight === 0 ? 10 : Math.round(sum / weight);
  };

  const categoryScores = {
    cleanCode: weightedAvg("cleanCode"),
    performance: weightedAvg("performance"),
    security: weightedAvg("security"),
    testing: weightedAvg("testing"),
    architecture: weightedAvg("architecture"),
  };

  const scores: OverallScores = {
    ...categoryScores,
    overall: computeOverall(categoryScores),
  };

  // Deduplicate issues: same (filePath, lineStart, title) reported in adjacent
  // chunks (e.g., a function spanning chunk boundary) can collide.
  const seen = new Set<string>();
  const issues: Issue[] = [];
  for (const run of perFile) {
    for (const issue of run.issues) {
      const key = `${issue.filePath}:${issue.lineStart}:${issue.title}`;
      if (seen.has(key)) continue;
      seen.add(key);
      issues.push(issue);
    }
  }

  return { scores, issues, perFile, tokenUsage };
}
