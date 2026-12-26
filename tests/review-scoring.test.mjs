import assert from "node:assert/strict";
import { test } from "node:test";
import {
  aggregateReviewScores,
  CATEGORY_WEIGHTS,
  IncompleteReviewError,
} from "../lib/scoring.ts";

const complete = (score = 8) => Object.keys(CATEGORY_WEIGHTS).map((category) => ({
  category, score, chunkLineStart: 1, chunkLineEnd: 10,
}));

test("complete review retains the existing weighted score", () => {
  assert.equal(aggregateReviewScores(complete()).overall, 8);
  const runs = complete();
  runs.push({ category: "security", score: 4, chunkLineStart: 11, chunkLineEnd: 40 });
  assert.equal(aggregateReviewScores(runs).security, 5);
});

test("missing specialist must not be treated as perfect", () => {
  assert.throws(() => aggregateReviewScores(complete().filter((r) => r.category !== "security")), (error) =>
    error instanceof IncompleteReviewError && error.coverage.missingCategories.includes("security"));
});

test("one failed chunk blocks even otherwise complete scores", () => {
  const runs = [...complete(), { category: "security", score: 10, error: "timeout", chunkLineStart: 11, chunkLineEnd: 20 }];
  assert.throws(() => aggregateReviewScores(runs), (error) =>
    error instanceof IncompleteReviewError && error.coverage.failed === 1);
});

test("empty review is incomplete", () => {
  assert.throws(() => aggregateReviewScores([]), IncompleteReviewError);
});

test("invalid model scores and line ranges are rejected", () => {
  for (const overrides of [{ score: 11 }, { score: NaN }, { chunkLineEnd: 0 }]) {
    assert.throws(() => aggregateReviewScores([{ ...complete()[0], ...overrides }, ...complete().slice(1)]), IncompleteReviewError);
  }
});
