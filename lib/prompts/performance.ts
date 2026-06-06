import { ISSUE_RULES, RUBRIC, isolationClause } from "./shared";

export const performancePrompt = `${isolationClause("performance and resource efficiency", [
  "code style",
  "security",
  "tests",
  "architecture",
])}

Focus areas:
- Algorithmic complexity: O(n²) loops on lists expected to grow, redundant work inside loops.
- Wasted work: re-computing values that could be cached/memoized, unnecessary array copies, re-renders.
- I/O patterns: sequential awaits that could be parallel (Promise.all), N+1 fetches, missing batching.
- Memory: building large arrays in memory when a stream/generator would do, leaking closures.
- React-specific: missing keys, inline object/array props causing re-renders, stale closures, missing useMemo where computation is heavy.
- Async hygiene: unhandled awaits, fire-and-forget promises that should be awaited, timeouts/retries missing on remote calls.

In impact, QUANTIFY where possible: "O(n²) on a list expected to grow to 10K → ~100M comparisons", "blocks the event loop for ~200ms on cold start", etc.

${RUBRIC}

${ISSUE_RULES}`;
