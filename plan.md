# AI Code Reviewer Agent — Phased Implementation Plan

## Context

You're building a multi-agent AI system that analyzes a GitHub repository, scores it across engineering dimensions (clean code, performance, security, testing, architecture), persists results, surfaces trends, and analyzes developer behavior over time.

The defining feature: **every issue the AI reports comes with a complete remediation package** — *what* the issue is, *where* it lives (file + line range), *why* it's a problem, *what specifically* in the code is causing it, *step-by-step* how to fix it, and *replacement code* the user can copy. Generic "you have a security issue" output is the failure mode we're avoiding.

You're a beginner in AI/LLM application development, so this plan is structured as a learning curriculum. Each phase introduces a small set of new concepts, builds on the last, and ends with something demoable.

**Stack (locked):**
- **App framework:** Next.js **16.2.4** (App Router) + TypeScript + React 19 — ⚠️ breaking changes from older Next.js you may have seen; **always read `node_modules/next/dist/docs/` for the relevant API before writing route handlers, layouts, server actions, or middleware**
- **AI Provider:** OpenAI API — `gpt-4o-mini` for per-agent calls, `gpt-4o` for aggregation/behavior summarization
- **Database:** MongoDB Atlas + Mongoose 9
- **Styling:** Tailwind CSS v4
- **GitHub access:** Public repo URL + optional Personal Access Token until Phase 6 (then OAuth)
- **Charts (Phase 7+):** Recharts (install when needed)

**Project root:** `c:\ProjectX\projectz\` (Next.js scaffold + dependencies already in place).

**Note on API key:** OpenAI API key acquisition is deferred. Phases 0–1 can be coded against a stub; Phase 1 verification needs the key.

---

## Project Structure (target after Phase 4)

```
c:\ProjectX\projectz\
├── app/
│   ├── api/
│   │   └── analyze/route.ts           # POST endpoint
│   ├── repos/[id]/page.tsx            # Repo detail
│   ├── layout.tsx                     # (already exists)
│   └── page.tsx                       # Home (URL input)
├── agents/                            # one specialized agent per file
│   ├── cleanCode.ts
│   ├── performance.ts
│   ├── security.ts
│   ├── testing.ts
│   └── architecture.ts
├── lib/
│   ├── openai.ts                      # OpenAI client + chat helper
│   ├── github.ts                      # GitHub API wrapper
│   ├── mongo.ts                       # Cached Mongoose connection
│   ├── chunker.ts                     # Code splitting
│   ├── orchestrator.ts                # Runs all agents
│   ├── scoring.ts                     # Weighted score aggregation
│   ├── schemas/                       # Zod / JSON schemas for structured output
│   │   └── issue.ts                   # The rich Issue schema
│   └── prompts/                       # System prompts as separate files
├── models/
│   ├── Repo.ts
│   ├── Analysis.ts
│   └── User.ts                        # Phase 6+
├── components/
│   ├── ScoreCard.tsx
│   ├── IssueCard.tsx                  # Rich issue → cause → fix card
│   ├── CodeDiff.tsx                   # Current vs suggested side-by-side
│   └── TrendChart.tsx                 # Phase 7+
├── .env.local                         # OPENAI_API_KEY, MONGODB_URI, GITHUB_TOKEN
└── README.md
```

---

## ⭐ The Rich Issue Schema (referenced from Phase 2 onward)

Every agent must return issues conforming to this shape. This is what makes the project useful instead of generic.

```ts
// lib/schemas/issue.ts
type Severity = "low" | "medium" | "high" | "critical";

interface Issue {
  // WHERE
  filePath: string;             // e.g., "src/api/login.ts"
  lineStart: number;            // 1-indexed
  lineEnd: number;

  // WHAT
  category: "cleanCode" | "performance" | "security" | "testing" | "architecture";
  severity: Severity;
  title: string;                // one-line summary, e.g., "SQL injection via string concatenation"

  // CURRENT CODE (the offending snippet, copied verbatim from the file)
  currentCode: string;

  // WHY
  rootCause: string;            // the underlying engineering principle violated
                                // e.g., "User input is interpolated directly into a SQL query without parameterization."
  causeAnalysis: string;        // what specifically in THIS code triggers the issue
                                // e.g., "Line 42 builds the query string with `+ userId +`, bypassing the driver's
                                //        parameter binding. Any caller can inject SQL."
  impact: string;               // concrete consequence
                                // e.g., "Attacker can read/modify/delete arbitrary rows in the users table."

  // HOW TO FIX
  fixSteps: string[];           // ordered, actionable steps
                                // e.g., ["Replace the string concat with a parameterized query.",
                                //        "Use the `?` placeholder and pass userId as a bound parameter.",
                                //        "Add an integration test asserting injection input is rejected."]
  suggestedCode: string;        // drop-in replacement for `currentCode`
  effortMinutes: number;        // rough estimate, helps prioritization

  // OPTIONAL
  references?: string[];        // CWE / OWASP / MDN / Next.js docs links
}
```

Why each field is non-negotiable:
- `filePath` + `lineStart`/`lineEnd` make the issue **navigable** (the UI links straight to the line).
- `currentCode` + `suggestedCode` enable a **diff view** — by far the highest-value UI.
- `rootCause` teaches the *principle*; `causeAnalysis` ties it to *this specific code*. Without both, advice feels generic.
- `fixSteps` give an action plan even when `suggestedCode` doesn't fit cleanly.
- `severity` + `effortMinutes` enable "what should I fix first?" prioritization.

---

## Phase 0 — Bootstrap (mostly done; ~30 min remaining)

**Already done:**
- Next.js 16 + TypeScript + Tailwind scaffolded at `c:\ProjectX\projectz\`
- Dependencies installed: `mongoose`, `openai`, `next 16`, `react 19`, `tailwind 4`
- Git repo initialized

**Remaining tasks:**
1. Create free **MongoDB Atlas** cluster → grab connection string
2. Generate a **GitHub Personal Access Token** (classic, scope `public_repo`) — boosts rate limit from 60/hr to 5000/hr
3. Create [`.env.local`](.env.local) with `MONGODB_URI`, `GITHUB_TOKEN`, and a placeholder `OPENAI_API_KEY=` (fill in at Phase 1)
4. Verify `.env.local` is in [`.gitignore`](.gitignore)
5. `npm run dev` → confirm starter page loads

**Verification:** Localhost loads; env file in place; no secrets committed.

---

## Phase 1 — First AI Call (~2–3 hours)

**Goal:** Hardcode one snippet of code, send to OpenAI, render the response. No GitHub or DB yet.

### Concepts to learn (foundation — go slow)
- **LLM API call shape:** `messages: [{role, content}]` + `model` → completion. Roles are `system` (rules/persona), `user` (input), `assistant` (prior model output).
- **System vs user prompts:** put rules in system prompt; rules there are harder to override.
- **Tokens:** ~4 chars per token. A 300-line file ≈ 1500–3000 tokens. You pay per token in *and* out.
- **Temperature:** `0` = deterministic, `0.7` = creative. **For code review use `0`** — consistent scoring.
- **Models:** start with `gpt-4o-mini` (cheap). Escalate to `gpt-4o` only when reasoning quality suffers.
- **Next.js 16 route handlers:** read `node_modules/next/dist/docs/01-app/` for the current `route.ts` signature before writing one — they changed between versions.

### Tasks
1. ⚠️ Read Next.js 16 docs on route handlers from bundled `node_modules/next/dist/docs/01-app/` first
2. [`lib/openai.ts`](lib/openai.ts) — export `openai` client and a `chat({ system, user })` helper
3. [`app/api/analyze/route.ts`](app/api/analyze/route.ts) — `POST` taking `{ code: string }`, returns raw AI text
4. [`app/page.tsx`](app/page.tsx) — replace starter page with textarea + button → POST to `/api/analyze` → `<pre>` for raw response
5. **Skip GitHub.** Paste code manually.

### Verification
Paste a small JS snippet → see AI feedback as plain text. Notice it's unstructured prose — *that's the problem Phase 2 fixes.*

---

## Phase 2 — GitHub Fetch + Rich Structured Output (~4–5 hours)

**Goal:** Fetch real repo files; force AI output into the rich Issue schema; render issues as cause-and-fix cards.

### Concepts to learn
- **REST APIs & pagination:** GitHub returns lists in pages of 100; `Link` header has `next`.
- **GitHub Contents/Trees API:** `GET /repos/{owner}/{repo}/git/trees/{branch}?recursive=1` returns the whole file tree.
- **Structured Outputs (the big one):** OpenAI's `response_format: { type: "json_schema", json_schema: {...} }` *guarantees* the response matches your schema at the token-sampling level. Invalid JSON literally cannot be generated.
- **Why structured > free-text:** parsing prose is fragile. With JSON schema, every field is mandatory, typed, and validated for free.
- **Per-issue grounding:** to get accurate `filePath` and `lineStart/lineEnd`, prepend each file with line numbers when sending to the model: `1| const x = ...\n2| ...`. Without this, line numbers will hallucinate.

### Tasks
1. [`lib/schemas/issue.ts`](lib/schemas/issue.ts) — define the **Rich Issue Schema** (above) as both a TypeScript type and a JSON schema for OpenAI
2. [`lib/github.ts`](lib/github.ts) — `parseRepoUrl`, `listFiles`, `getFileContent`. Filter to `.js .jsx .ts .tsx`. Cap at 10 files for now.
3. Update [`lib/openai.ts`](lib/openai.ts) `chat()` to accept `responseSchema` and pass `response_format: { type: "json_schema", ... }`
4. **Critical: line-number prefix utility** — `withLineNumbers(code)` returns code with `N| ` prefix on each line. Always pass this to the model so file/line citations are grounded.
5. Update prompt to demand the full Issue schema with all 11 fields. Be explicit: *"Every issue MUST include `currentCode` (verbatim from the snippet), `causeAnalysis` (specific to this code), and `suggestedCode` (the replacement)."*
6. [`app/api/analyze/route.ts`](app/api/analyze/route.ts) — accept `{ repoUrl }`, fetch files, call AI per file, return `{ scores, issues: Issue[] }`
7. UI components:
   - [`components/ScoreCard.tsx`](components/ScoreCard.tsx) — score per dimension
   - [`components/IssueCard.tsx`](components/IssueCard.tsx) — collapsible card with sections: **Where** (file:lines), **What** (title + severity badge), **Why** (rootCause + causeAnalysis + impact), **How to Fix** (fixSteps + diff view)
   - [`components/CodeDiff.tsx`](components/CodeDiff.tsx) — render `currentCode` vs `suggestedCode` side-by-side with red/green highlighting; copy button on suggestedCode

### Verification
Paste a real public repo URL (e.g., `https://github.com/octocat/Hello-World` or a small repo of yours). For every issue:
- File path and line numbers are real (verify by opening the file on GitHub)
- `currentCode` exactly matches the code in the file at those lines
- `causeAnalysis` references variables/lines actually present
- `suggestedCode` is copy-pasteable and replaces `currentCode` cleanly
- The diff component renders both sides legibly

If line numbers are wrong, the line-number-prefix step (#4) is the fix.

---

## Phase 3 — MongoDB Persistence (~2–3 hours)

**Goal:** Save every analysis. Re-open old ones.

### Concepts to learn
- **Document DB vs SQL:** MongoDB stores JSON-like documents — natural fit for nested AI output with variable shape.
- **Mongoose schemas:** TypeScript interfaces + runtime validation + auto-`createdAt`/`updatedAt`.
- **Connection caching in Next.js:** dev hot-reload would create a new Mongo connection per request and exhaust the pool. Cache the connection on `global` (standard Mongoose-on-Next.js pattern).

### Tasks
1. [`lib/mongo.ts`](lib/mongo.ts) — cached connection helper using the `global._mongooseCache` pattern
2. [`models/Repo.ts`](models/Repo.ts) — `{ githubUrl, owner, repoName, lastAnalyzedAt }`
3. [`models/Analysis.ts`](models/Analysis.ts) — `{ repoId, scores, issues: Issue[], rawAgentOutputs, createdAt }`. **Note: full Issue objects with all 11 fields are stored** — no lossy summarization.
4. After AI call in `/api/analyze`: upsert Repo, insert Analysis
5. New route `GET /api/repos/[id]` → returns repo + last analysis
6. New page [`app/repos/[id]/page.tsx`](app/repos/[id]/page.tsx) — list of past analyses with timestamps; click into one to see the full issue cards

### Verification
Run analysis twice on the same repo → see two records. Refresh — they persist with all rich-schema data intact.

---

## Phase 4 — Multi-Agent System (~5–6 hours) ⭐ Core differentiator

**Goal:** Replace the single mega-prompt with 5 specialized agents that run in parallel, each producing rich-schema issues for its domain only.

### Concepts to learn
- **What "agents" mean *here*:** a specialized LLM call with a tightly scoped system prompt. Not autonomous tool-using agents.
- **Why specialization beats one mega-prompt:** one prompt asking for 5 things spreads attention thin; quality drops. Splitting into 5 focused prompts roughly doubles output quality at ~5× the cost. Worth it.
- **Prompt isolation:** each agent's system prompt explicitly says *"You are ONLY a [security/performance/etc.] reviewer. Ignore other categories. If an issue overlaps, only report the [your-category] angle."* Without this, agents drift and you get duplicate issues.
- **Parallel execution:** `Promise.all([cleanCode.analyze(...), performance.analyze(...), ...])` runs all 5 calls concurrently. Wall time ≈ slowest agent, not sum.
- **Cost awareness:** 5 agents × N files × ~2K tokens = real money. `gpt-4o-mini` for agents; cap files until Phase 5.

### Tasks
1. Five agent files: [`agents/cleanCode.ts`](agents/cleanCode.ts), [`agents/performance.ts`](agents/performance.ts), [`agents/security.ts`](agents/security.ts), [`agents/testing.ts`](agents/testing.ts), [`agents/architecture.ts`](agents/architecture.ts)
2. Each exports `async function analyze(code: string, filePath: string): Promise<AgentResult>` where `AgentResult = { score: number, issues: Issue[] }` — issues use the same rich schema
3. Each agent has its own system prompt in [`lib/prompts/`](lib/prompts/) with **domain-specific guidance for each Issue field**:
   - Security agent: `references` should cite CWE/OWASP IDs
   - Performance agent: `impact` should quantify (e.g., "O(n²) on a list expected to grow to 10K items")
   - Clean code agent: `rootCause` should name the principle (DRY, SRP, etc.)
4. [`lib/orchestrator.ts`](lib/orchestrator.ts) — `runAllAgents(code, path)` does `Promise.all` of all 5
5. [`lib/scoring.ts`](lib/scoring.ts) — weighted overall: `cleanCode 0.2 + performance 0.2 + security 0.25 + testing 0.15 + architecture 0.2`
6. [`models/Analysis.ts`](models/Analysis.ts) — store per-agent results separately so you can audit which agent flagged what
7. Update UI: 5 score cards (one per dimension); issue list groups/filters by agent

### Verification
- Single analyze call triggers 5 OpenAI calls (check OpenAI usage dashboard)
- Dashboard shows 5 distinct score cards
- The same vulnerability flagged by Security is *not* duplicated by Performance — agents stay in their lane
- Each issue still carries the full rich schema; click any issue → see what/where/why/how-to-fix

---

## Phase 5 — Code Chunking & Scaling (~3–4 hours)

**Goal:** Don't break on a 5000-line file. Don't blow the rate limit on a 200-file repo.

### Concepts to learn
- **Context windows vs quality:** `gpt-4o-mini` accepts 128K tokens but quality measurably degrades past ~30K (the "lost in the middle" problem). Smaller chunks = stronger signal.
- **Chunking strategies:**
  - **Line-based** (every N lines) — simple, breaks mid-function
  - **Function-based** (regex split on `function`, `class`, arrow exports) — preferred, harder
  - **AST-based** (`@babel/parser`) — best, defer until needed
- **Map-reduce:** map each chunk → AI scores → reduce by line-weighted average to a file-level score → reduce again to repo-level
- **Rate limiting:** OpenAI tier-1 = 500 req/min. With 5 agents × 50 files = 250 calls. Use `p-limit` (concurrency=5) or a simple queue.
- **Line-number preservation across chunks:** when chunking, the line-number prefix must use the *original* file line numbers, not chunk-local ones — otherwise issue citations get useless

### Tasks
1. [`lib/chunker.ts`](lib/chunker.ts) — `chunkFile(content)`: if file < 300 lines, return as one chunk; else split on `function`/`class`/`export const` boundaries (regex first, AST optional later)
2. Chunker must preserve original line numbers in metadata so the line-prefix utility can label correctly
3. Refactor [`lib/orchestrator.ts`](lib/orchestrator.ts): file → chunks → 5 agents per chunk → aggregate
4. `npm install p-limit` — wrap all OpenAI calls in `pLimit(5)`
5. Add `progress` field to Analysis so UI can poll and show "12/50 files analyzed"
6. Test on a real medium-sized repo (~30 files, your own code)

### Verification
- Analyze a 50+ file repo without rate-limit errors or timeouts
- An issue flagged in a chunked large file still has correct *original-file* line numbers
- Score for a 1000-line file feels meaningful (not just an average of noise)

---

## Phase 6 — GitHub OAuth + Repo Picker (~4–5 hours)

**Goal:** Real users log in and analyze their own repos.

### Concepts to learn
- **OAuth 2.0 flow:** redirect → GitHub approves → callback with `code` → exchange for `access_token` → use for API calls. NextAuth (Auth.js v5) handles this.
- **Sessions vs JWT:** Auth.js defaults to JWT in cookies — fine for this project.
- **Scopes:** `read:user` + `public_repo` (or `repo` for private).
- **Next.js 16 middleware/auth:** verify in bundled docs how middleware integrates with Auth.js — patterns shifted between Next.js versions.

### Tasks
1. ⚠️ Re-read `node_modules/next/dist/docs/` on middleware + server actions for v16
2. `npm install next-auth@beta`
3. Register OAuth app at github.com/settings/developers
4. [`app/api/auth/[...nextauth]/route.ts`](app/api/auth/[...nextauth]/route.ts) — GitHub provider
5. [`models/User.ts`](models/User.ts) — `{ email, githubId, accessTokenEncrypted }` (encrypt the token)
6. Add `userId` foreign key to `Repo`
7. New `/api/my-repos` route — calls GitHub API with user's token, lists their repos
8. [`components/RepoPicker.tsx`](components/RepoPicker.tsx) — searchable dropdown
9. Protect `/api/analyze` — require auth

### Verification
- Logged out → can't analyze
- Logged in → see your own repos in dropdown → pick one → full analysis runs against it

---

## Phase 7 — History & Trends Dashboard (~3–4 hours)

**Goal:** "Your security score went 6.2 → 7.8 over three weeks. Performance regressed 5%."

### Concepts to learn
- **Time-series in MongoDB:** sort + limit on `createdAt`. No special collection at this scale.
- **Diff metrics:** `current.score - previous.score` per dimension; flag biggest movers.
- **Issue diffs:** issues that *appeared* in latest but not previous = regressions; ones that *disappeared* = wins.
- **Recharts:** `<LineChart>` with one line per dimension.

### Tasks
1. `GET /api/repos/[id]/history` → all analyses, oldest → newest
2. `npm install recharts`
3. [`app/repos/[id]/trends/page.tsx`](app/repos/[id]/trends/page.tsx) — multi-line chart per dimension
4. [`lib/diff.ts`](lib/diff.ts) — `computeDelta(current, previous)` → `{ dimension, deltaPct, direction }[]` and `computeIssueDiff(currentIssues, previousIssues)` matching by `(filePath, lineStart, title)`
5. Insight banner: "🟢 Performance ↑12%" / "🔴 Security ↓5%"
6. "New regressions" list — issues introduced since last analysis, each rendered with the same rich `IssueCard`

### Verification
Run 3+ analyses over a few minutes (modify the repo between runs to introduce/fix issues) → trends page shows chart + delta badges + a regressions list with full fix-cards.

---

## Phase 8 — Developer Behavior Analysis (~5–6 hours) 🔥 Standout feature

**Goal:** Insights from *commit patterns*, not just code state. This is what differentiates the project from generic linters.

### Concepts to learn
- **Commit mining:** GitHub Commits API gives `message`, `stats.additions/deletions`, `committer.date`. Aggregate over time.
- **Pattern metrics:**
  - Avg lines changed per commit (large commits = harder review)
  - % of commits whose message starts with `fix`/`bug` (fix ratio = quality proxy)
  - Time-of-day distribution (late-night → fatigue → bugs?)
  - Refactor lateness (refactor commits clustered before deadlines = tech debt buildup)
- **Hybrid AI pattern:** compute *deterministic stats in code*, then ask AI to *summarize them in plain English*. LLMs are bad at counting — never let them do the math.

### Tasks
1. Extend [`lib/github.ts`](lib/github.ts) — `fetchCommits(owner, repo, since)` with pagination
2. [`lib/behaviorAnalyzer.ts`](lib/behaviorAnalyzer.ts) — pure-TS metrics calculator → `{ avgCommitSize, fixRatio, hourDistribution, refactorLateness, ... }`
3. [`agents/behavior.ts`](agents/behavior.ts) — takes the metrics object → AI summarizes into 3–5 actionable insights, each with a concrete recommendation (mini fix-steps for *behavior*, mirroring the rich Issue idea)
4. [`app/repos/[id]/behavior/page.tsx`](app/repos/[id]/behavior/page.tsx) — show stats cards + AI-generated paragraph + recommended habit changes
5. Save behavior analysis on the Analysis doc

### Verification
See output like: *"60% of your commits are fixes — consider TDD. Most commits land 11pm–2am — late-night code correlates with 2× bug rate in your history."* Every insight should have a concrete next-action.

---

## Phase 9 — Polish & Deploy (~3–4 hours)

**Goal:** Portfolio-ready and deployed.

### Concepts to learn
- **OpenAI prompt caching:** prompt prefixes ≥1024 tokens are auto-cached, 50% discount on cache hits. Structure prompts with **stable system prompt first, variable code last** to maximize hits across files.
- **Rate-limit handling:** catch 429s, exponential backoff (`p-retry`).
- **Loading UX:** Next.js `loading.tsx` + Suspense boundaries (verify v16 patterns in bundled docs).
- **Vercel deploy:** push to GitHub → import to Vercel → set env vars.

### Tasks
1. Reorder all prompts: stable instructions first, code last → maximize cache hits
2. Wrap OpenAI calls with retry + backoff
3. `loading.tsx` skeletons everywhere
4. Error boundaries on every route
5. **"Apply this fix" UX polish** — on each `IssueCard`, copy-button for `suggestedCode` + a "Show me where" button that scrolls/links to the file:line. (Real PR auto-fix is a v2 feature.)
6. README with screenshots, "How it works," and an honest cost table
7. Deploy to Vercel; MongoDB Atlas already cloud
8. Cost dashboard (optional): track `total_tokens` per analysis

### Verification
Public URL works. Re-analyzing the same repo is visibly cheaper (check OpenAI dashboard for cache hits). Every issue card has a working copy-button.

---

## Critical Files Reference

| File | First touched | Purpose |
|---|---|---|
| [`lib/openai.ts`](lib/openai.ts) | Phase 1 | OpenAI client + `chat()` with structured outputs |
| [`lib/schemas/issue.ts`](lib/schemas/issue.ts) | Phase 2 | The rich Issue schema — used by every agent |
| [`lib/github.ts`](lib/github.ts) | Phase 2 | Repo URL parsing + file/commit fetching |
| [`lib/mongo.ts`](lib/mongo.ts) | Phase 3 | Cached Mongoose connection |
| [`models/Analysis.ts`](models/Analysis.ts) | Phase 3 | Core data model — evolves through phases |
| [`agents/*.ts`](agents/) | Phase 4 | One specialized agent per file |
| [`lib/orchestrator.ts`](lib/orchestrator.ts) | Phase 4 | Parallel agent runner |
| [`lib/chunker.ts`](lib/chunker.ts) | Phase 5 | Code splitting with line-number preservation |
| [`components/IssueCard.tsx`](components/IssueCard.tsx) | Phase 2 | The remediation UI — what/where/why/how |
| [`components/CodeDiff.tsx`](components/CodeDiff.tsx) | Phase 2 | Current vs suggested side-by-side |
| [`lib/behaviorAnalyzer.ts`](lib/behaviorAnalyzer.ts) | Phase 8 | Commit-pattern metrics (deterministic) |

---

## Cost Awareness

| Phase | Per-analysis cost (est, gpt-4o-mini) |
|---|---|
| 1–2 | $0.001–0.005 |
| 3 | same as 2 |
| 4 (5 agents) | $0.01–0.05 |
| 5 (chunked, 50-file repo) | $0.10–0.50 |
| 8 (+ behavior) | + $0.05 |

Set a **monthly cap of $10** in the OpenAI dashboard while learning. Phase 5 on large repos is where it adds up.

---

## What we are NOT building (explicit non-goals)

- ❌ Self-hosted models (Ollama, Llama)
- ❌ Languages beyond JS/TS/JSX/TSX
- ❌ GitHub PR auto-comments / webhooks (great v2 feature)
- ❌ Real-time multi-user collaboration
- ❌ Provider abstraction layer (locked to OpenAI to keep simple)
- ❌ Auto-applying fixes to the user's repo (v2; for now, copy-button only)

---

## End-to-End Verification (after Phase 9)

1. Visit deployed URL → log in with GitHub
2. Pick a repo → click Analyze
3. Watch progress (X/Y files) → see 5 agent score cards + grouped issue list
4. Click any issue → see **Where** (file:lines), **What** (title + severity), **Why** (rootCause + causeAnalysis + impact), **How to Fix** (steps + side-by-side diff with copy-button)
5. Wait, modify the repo, re-analyze → see 2 entries in history
6. Open Trends → chart, delta badges, regressions list (each regression is a full fix-card)
7. Open Behavior → AI-generated commit-pattern insights with habit recommendations
8. Check MongoDB Atlas → Analysis docs stored with full per-issue data
9. Check OpenAI dashboard → cache-hit % > 0 on repeat analyses

---

## Privacy & Data Retention (cross-phase)

**Default behavior of OpenAI:** the organization owner of the API key can read every prompt sent and every response returned, in the platform.openai.com Logs dashboard, retained ~30 days. This includes the full source code we send for review.

**For this project:** since we send code from public repos (and later, the user's own repos), the org admin of whatever key is configured can read all of it.

### Mitigations applied in this codebase

- **`store: false`** is passed on every OpenAI Chat Completions call from [`lib/openai.ts`](lib/openai.ts) (`chat()` and `chatJson()`). This opts out of dashboard log retention. The call still executes; OpenAI just doesn't keep the prompt/response on their dashboard.

### What `store: false` does NOT do

- It does **not** prevent OpenAI from briefly processing data during the request (impossible — the model reads the prompt to generate output).
- It does **not** prevent abuse-monitoring buffers (~30-day automated holds for safety review).
- True "no data ever lands on OpenAI infra in retained form" requires an enterprise **Zero Data Retention** agreement — not available on hobby/Plus tiers.

### Operational guidance

- **Use your own API key** (not a shared/employer key) when analyzing private code.
- Treat `store: false` as defense-in-depth, not as a privacy guarantee.
- For HIPAA/GDPR-grade workloads, OpenAI Chat Completions is not appropriate without an enterprise ZDR contract.

---

## How to use this plan

- **Don't skip phases** — each one teaches a concept the next assumes.
- **Re-read "Concepts to learn"** *before* coding the phase. Tab over to OpenAI/Mongoose/Next.js docs.
- ⚠️ **For any Next.js feature, read `node_modules/next/dist/docs/` first** — v16 has breaking changes from older versions you may have seen.
- **Commit at the end of every phase** with a tag like `phase-2-complete`.
- **If a phase takes 3× the estimate, ask for help** — don't grind silently.
