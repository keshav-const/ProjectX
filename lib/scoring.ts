import type { IssueCategory } from "@/lib/schemas/issue";

// Weights per category — must sum to 1.0. Security weighted highest because
// the failure mode is worst; testing slightly lower because absence ≠ risk.
export const CATEGORY_WEIGHTS: Record<IssueCategory, number> = {
  cleanCode: 0.2,
  performance: 0.2,
  security: 0.25,
  testing: 0.15,
  architecture: 0.2,
};

export interface CategoryScores {
  cleanCode: number;
  performance: number;
  security: number;
  testing: number;
  architecture: number;
}

export interface OverallScores extends CategoryScores {
  overall: number;
}

export function computeOverall(scores: CategoryScores): number {
  const weighted =
    scores.cleanCode * CATEGORY_WEIGHTS.cleanCode +
    scores.performance * CATEGORY_WEIGHTS.performance +
    scores.security * CATEGORY_WEIGHTS.security +
    scores.testing * CATEGORY_WEIGHTS.testing +
    scores.architecture * CATEGORY_WEIGHTS.architecture;
  return Math.round(weighted);
}

// An AI review is a hypothesis, not a verified defect. Never publish a score
// when a required specialist/chunk failed or was absent.
export interface ScoredRun {
  category: IssueCategory;
  chunkLineStart: number;
  chunkLineEnd: number;
  score: number;
  error?: string | null;
}

export interface ReviewCoverage {
  attempted: number;
  succeeded: number;
  failed: number;
  missingCategories: IssueCategory[];
}

export class IncompleteReviewError extends Error {
  readonly coverage: ReviewCoverage;

  constructor(coverage: ReviewCoverage) {
    super("Review incomplete: one or more required specialist analyses failed. No score was published; please retry.");
    this.name = "IncompleteReviewError";
    this.coverage = coverage;
  }
}

export function aggregateReviewScores(runs: ScoredRun[]): OverallScores {
  const categories = Object.keys(CATEGORY_WEIGHTS) as IssueCategory[];
  const totals = Object.fromEntries(
    categories.map((category) => [category, { sum: 0, weight: 0 }]),
  ) as Record<IssueCategory, { sum: number; weight: number }>;
  let succeeded = 0;
  for (const run of runs) {
    const weight = run.chunkLineEnd - run.chunkLineStart + 1;
    if (
      run.error != null ||
      !Number.isInteger(run.score) || run.score < 1 || run.score > 10 ||
      !Number.isSafeInteger(weight) || weight <= 0 ||
      !Object.hasOwn(totals, run.category)
    ) continue;
    const total = totals[run.category];
    total.sum += run.score * weight;
    total.weight += weight;
    succeeded++;
  }
  const missingCategories = categories.filter((key) => totals[key].weight === 0);
  if (succeeded !== runs.length || missingCategories.length > 0) {
    throw new IncompleteReviewError({
      attempted: runs.length,
      succeeded,
      failed: runs.length - succeeded,
      missingCategories,
    });
  }
  const scores = Object.fromEntries(
    categories.map((key) => [key, Math.round(totals[key].sum / totals[key].weight)]),
  ) as unknown as CategoryScores;
  return { ...scores, overall: computeOverall(scores) };
}
