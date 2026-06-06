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

// Average a list of integers, rounded. Returns 10 (best) when list is empty
// so missing data doesn't drag the score down.
export function avg(scores: number[]): number {
  if (scores.length === 0) return 10;
  return Math.round(scores.reduce((a, b) => a + b, 0) / scores.length);
}
