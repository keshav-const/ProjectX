# ProjectX — Verified Software Intelligence

ProjectX V2 adds an evidence-driven software investigation path alongside the existing reviewer. V2 includes commit-pinned Python and native TypeScript differential witnesses, bounded execution, immutable input manifests, and an evidence viewer. Experimental Docker/gVisor (runsc) execution passed dedicated synthetic isolation probes, but is not approved for arbitrary untrusted code.

The V2 investigation service supports an opt-in PostgreSQL profile with OAuth identity persistence, signed GitHub intake, grant revocation, pinned indexes, a fixture queue and expiring worker claims. Legacy deployments retain MongoDB and SQLite. A production-build HTTP test uses seeded Auth.js sessions and restricted SQL logins. The live GitHub App source acquisition passed separately. Interactive GitHub OAuth and external webhook delivery remain pending.

Phase 4 retrieves cited context from two commits, validates structured hypotheses and limits model usage. The private API records single-use review decisions for fixed synthetic fixtures. Generated tests are never executed here. Live model quality and production isolation still require validation.

- [PostgreSQL runtime, grants and tests](docs/postgresql-development.md)
- [Owner-only hosted SQL setup](docs/phase3-hosted-setup.md)
- [Phase 4 planner, provider check and review procedure](docs/phase4-planner.md)
- [Phase 3 service and integration runbook](docs/phase3-service.md)
- [Phase 3 validation evidence](docs/phase3-validation.md)
- [Owner-provisioned live GitHub App and OAuth setup](docs/phase3-live-setup.md)
- [Local investigator quickstart](docs/local-investigation.md)
- [Architecture and evidence contract](docs/architecture-v2.md)
- [Technical decisions and alternatives](decision.md)
- [V2 roadmap and acceptance gates](docs/roadmap-v2.md)
- [Execution security, threat model and live validation runbook](docs/execution-security.md)

### Try the V2 evidence workflow

```sh
python -m investigator.demo --output .projectx/demo.json
python -m investigator.demo --runtime node-typescript --output .projectx/demo-node.json
npm ci
npm run dev
```

Open `/investigations` and import the generated report. Use Python 3.12+ and Node.js 24.12+ on Linux/macOS. The demo executes actual original synthetic tests and uses no API credentials. The local runner is **not a security sandbox**.

## Existing reviewer (V1)

Multi-agent code-review system. Sign in with GitHub → pick a repo → five specialist AI agents (clean code, performance, security, testing, architecture) review selected source files in parallel and produce structured, actionable issues with file paths, line numbers, root cause, fix steps, and drop-in suggested code.

Plus:

- **History & trends** — re-analyze any repo, see scores over time, get a regression list for new issues vs the last run.
- **Developer behavior** — mines commit history for patterns (fix ratio, night-owl commits, message hygiene, burst commits) and turns metrics into coaching insights.

## Stack

- **Next.js 16** (App Router) + React 19 + TypeScript
- **Tailwind v4**
- **OpenAI** (`gpt-4o-mini` for agents, `gpt-4o` for behavior interpretation) with structured outputs (strict JSON schema), prompt caching, `store: false` for privacy
- **MongoDB Atlas** + Mongoose
- **Auth.js v5** (NextAuth beta) — GitHub OAuth, JWT session
- **Recharts** for trend charts
- **p-limit** + **p-retry** for OpenAI concurrency / retry

## Architecture

```
Repo URL or picker
   │
   ▼
GitHub API (lib/github.ts)      ← uses user's OAuth access token
   │ list files (≤30), fetch content
   ▼
Chunker (lib/chunker.ts)         ← splits large files on function boundaries,
   │                                preserves real line numbers
   ▼
Orchestrator (lib/orchestrator.ts)
   │  for each (chunk × agent)  ── Promise.all
   ▼
5 Specialist Agents (agents/*)   ← each: own system prompt, strict JSON schema,
   │                                 returns score + Issue[] in its domain only
   ▼
Coverage gate + score aggregation (lib/scoring.ts) ← weighted overall; incomplete runs rejected
Issue dedup
   ▼
MongoDB persist → response → UI
```

Behavior pipeline is separate:

```
GitHub commits API → deterministic metrics (lib/behaviorAnalyzer.ts) → gpt-4o (agents/behavior.ts) → insights
```

The "hybrid pattern" — compute every number in TS, only ask the AI to interpret — keeps LLM hallucination out of the metrics.

## Setup

### 1. Clone + install

```bash
git clone <repo>
cd projectz
npm install
```

### 2. Environment

Create `.env.local`:

```
# OpenAI
OPENAI_API_KEY=sk-...
OPENAI_CONCURRENCY=8           # optional, defaults to 8

# MongoDB (Atlas free tier works)
MONGO_URI=mongodb+srv://user:pass@cluster.mongodb.net/projectz?retryWrites=true

# GitHub fallback PAT (used when no user is signed in; raises anonymous rate limit)
GITHUB_PAT=ghp_...

# Auth.js
AUTH_SECRET=                   # node -e "console.log(require('crypto').randomBytes(32).toString('base64'))"
AUTH_GITHUB_ID=...             # OAuth app client id
AUTH_GITHUB_SECRET=...         # OAuth app client secret

# Optional
ANALYZE_FILE_LIMIT=30          # max files per analysis
BEHAVIOR_MAX_COMMITS=200       # commit history depth
```

### 3. GitHub OAuth app

Register at https://github.com/settings/developers:

- Homepage URL: `http://localhost:3000`
- Authorization callback URL: `http://localhost:3000/api/auth/callback/github`
- Scopes used: `read:user user:email public_repo`

Copy client ID + secret into `.env.local`.

### 4. MongoDB Atlas

- Free tier cluster.
- Network Access → add `0.0.0.0/0` for dev (restrict for prod).
- Get connection string from "Connect" → "Drivers". Replace password placeholder.

### 5. Run

```bash
npm run dev
```

Open http://localhost:3000.

## Cost

Per analysis (gpt-4o-mini, 30 files, ~2 chunks/file, 5 agents):

| Item              | Tokens        | Cost      |
|-------------------|---------------|-----------|
| Input (prompts + code) | ~600K     | ~$0.09    |
| Output (JSON)     | ~120K         | ~$0.07    |
| **Per run**       |               | **~$0.16**|

Behavior page: ~$0.01 per call (gpt-4o, small payload).

Set a **monthly cap in OpenAI dashboard** while iterating. Repeat analyses of the same repo get cheaper via prompt caching (50% off cached input tokens).

## Privacy

- `store: false` on every OpenAI call → prompts/responses not retained in OpenAI dashboard logs.
- User's GitHub access token lives only in the JWE-encrypted session cookie. Not persisted to DB.
- Each user only sees their own repos/analyses (enforced by route auth + Mongo query filter + composite unique index).

Caveats: `store: false` doesn't prevent OpenAI's transient abuse-monitoring buffer (~30 day automated holds). True ZDR requires enterprise contract.

## Deploy (Vercel)

1. Push to GitHub.
2. Import to https://vercel.com/new.
3. Set the same env vars in Project Settings → Environment Variables.
4. Update GitHub OAuth app callback URL to `https://<your-domain>/api/auth/callback/github`.
5. Deploy.

MongoDB Atlas already cloud — no change.

## Project structure

```
agents/                      # 5 review agents + behavior agent
lib/
  openai.ts                  # client + retry + concurrency gate + usage tracking
  github.ts                  # REST wrapper with per-call user token
  mongo.ts                   # cached connection
  chunker.ts                 # function-boundary file splitting
  lineNumbers.ts             # line-prefix utility (line citation grounding)
  orchestrator.ts            # fan agents × chunks → aggregate
  scoring.ts                 # weighted overall score
  diff.ts                    # score + issue diffs for trends
  behaviorAnalyzer.ts        # deterministic commit-pattern metrics
  prompts/                   # one system prompt per agent
  schemas/                   # OpenAI strict JSON schemas
models/                      # Mongoose: User, Repo, Analysis
app/
  api/
    analyze/                 # POST: run full repo analysis
    auth/[...nextauth]/      # NextAuth handlers
    my-repos/                # GET: list user's GitHub repos
    repos/                   # GET: list user's analyzed repos
    repos/[id]/              # GET: repo + analyses summary
    repos/[id]/trends/       # GET: timeseries + last-two diff
    repos/[id]/behavior/     # GET: commit metrics + AI insights
    analyses/[id]/           # GET: full single analysis
  repos/                     # repo list, detail, trends, behavior pages
  analyses/[id]/             # analysis detail
  page.tsx                   # home (URL input + picker)
components/
  ScoreCard, IssueCard, CodeDiff, TrendChart, RepoPicker, CostPill,
  SessionProvider, Skeleton
auth.ts                      # Auth.js v5 config (GitHub provider, JWT, User upsert)
```

## License

MIT.
