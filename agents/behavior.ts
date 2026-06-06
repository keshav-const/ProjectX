import { chatJson } from "@/lib/openai";
import { behaviorPrompt } from "@/lib/prompts/behavior";
import {
  behaviorAnalysisSchema,
  type BehaviorAnalysis,
} from "@/lib/schemas/behavior";
import type { BehaviorMetrics } from "@/lib/behaviorAnalyzer";
import type { CodeWritingMetrics } from "@/lib/codeBehavior";

export interface ContributorContext {
  authorLabel: string; // login or name
  commitShareInRepo: number; // 0..1
  contributorRank: number; // 1-indexed, 1 = top committer
  totalContributors: number;
}

// gpt-4o for interpretation/writing. Cost ~$0.01 per call.
// Optional contributorContext shifts the prompt to focus on one individual.
export async function analyzeBehavior(
  metrics: BehaviorMetrics,
  contributor?: ContributorContext,
  codeMetrics?: CodeWritingMetrics,
): Promise<BehaviorAnalysis> {
  const codeBlock = codeMetrics
    ? `\n\ncodeWritingMetrics (sampled from recent commit diffs — describes HOW they write code, not when):
${JSON.stringify(codeMetrics, null, 2)}`
    : "";

  const userMsg = contributor
    ? `This metrics object describes ONE contributor (${contributor.authorLabel}) of ${contributor.totalContributors} on the repo.
They are ranked #${contributor.contributorRank} by commit count and account for ${(
        contributor.commitShareInRepo * 100
      ).toFixed(0)}% of all commits.
Focus on THIS contributor's patterns, not the project as a whole. Refer to them by name in findings.

commitMetrics (timing, message style, cadence):
${JSON.stringify(metrics, null, 2)}${codeBlock}`
    : `These metrics describe the WHOLE repository, aggregated across all contributors.

commitMetrics:
${JSON.stringify(metrics, null, 2)}${codeBlock}`;

  return chatJson<BehaviorAnalysis>({
    system: behaviorPrompt,
    user: userMsg,
    model: "gpt-4o",
    temperature: 0.2,
    responseSchema: behaviorAnalysisSchema as unknown as Parameters<
      typeof chatJson<BehaviorAnalysis>
    >[0]["responseSchema"],
  });
}
