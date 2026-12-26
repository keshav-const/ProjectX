import OpenAI from "openai";
import pLimit from "p-limit";
import pRetry, { AbortError } from "p-retry";

// The evidence viewer and build must not require model credentials. Initialize
// only when an authenticated review actually makes a model request.
let client: OpenAI | undefined;
function getClient(): OpenAI {
  return (client ??= new OpenAI({ apiKey: process.env.OPENAI_API_KEY }));
}

// Module-level concurrency limiter. Every OpenAI call goes through this gate so a
// single repo analysis can't blow the rate limit no matter how many agents/files
// fan out. Concurrency tuned for OpenAI tier-1 (500 rpm on gpt-4o-mini).
const CONCURRENCY = Number(process.env.OPENAI_CONCURRENCY ?? 8);
const limit = pLimit(CONCURRENCY);

// Tally token usage across the whole process. Reset per analysis from the route.
export interface TokenUsage {
  prompt: number;
  completion: number;
  total: number;
  cachedPrompt: number; // OpenAI auto-cached prefix tokens (50% discount)
}

export function emptyUsage(): TokenUsage {
  return { prompt: 0, completion: 0, total: 0, cachedPrompt: 0 };
}

export function addUsage(into: TokenUsage, from: TokenUsage): void {
  into.prompt += from.prompt;
  into.completion += from.completion;
  into.total += from.total;
  into.cachedPrompt += from.cachedPrompt;
}

// A JSON schema entry compatible with OpenAI's structured-outputs feature.
// `strict: true` forces the model to produce output that exactly matches `schema`.
export interface ResponseSchema {
  name: string;
  strict: boolean;
  schema: Record<string, unknown>;
}

export type ChatArgs = {
  system: string;
  user: string;
  model?: string;
  temperature?: number;
  usage?: TokenUsage;
};

export type ChatJsonArgs = ChatArgs & {
  responseSchema: ResponseSchema;
};

// Retry policy: 3 attempts total, exponential backoff. 4xx (except 429) aborts
// immediately — those are client errors and retrying won't help.
async function withRetry<T>(fn: () => Promise<T>): Promise<T> {
  return pRetry(
    async () => {
      try {
        return await fn();
      } catch (err) {
        const status =
          (err as { status?: number }).status ??
          (err as { response?: { status?: number } }).response?.status;
        if (status && status >= 400 && status < 500 && status !== 429) {
          throw new AbortError(
            (err as Error).message || `OpenAI error ${status}`,
          );
        }
        throw err;
      }
    },
    { retries: 2, minTimeout: 1000, factor: 2 },
  );
}

interface OpenAIUsage {
  prompt_tokens?: number;
  completion_tokens?: number;
  total_tokens?: number;
  prompt_tokens_details?: { cached_tokens?: number };
}

function recordUsage(
  target: TokenUsage | undefined,
  u: OpenAIUsage | undefined,
): void {
  if (!target || !u) return;
  target.prompt += u.prompt_tokens ?? 0;
  target.completion += u.completion_tokens ?? 0;
  target.total += u.total_tokens ?? 0;
  target.cachedPrompt += u.prompt_tokens_details?.cached_tokens ?? 0;
}

export async function chat({
  system,
  user,
  model = "gpt-4o-mini",
  temperature = 0,
  usage,
}: ChatArgs): Promise<string> {
  const response = await limit(() =>
    withRetry(() =>
      getClient().chat.completions.create({
        model,
        temperature,
        store: false,
        messages: [
          { role: "system", content: system },
          { role: "user", content: user },
        ],
      }),
    ),
  );
  recordUsage(usage, response.usage as OpenAIUsage | undefined);
  return response.choices[0]?.message?.content ?? "";
}

// Structured-output variant: the response is guaranteed to match `responseSchema.schema`.
// Throws if the model refuses (refusal) or returns no content.
export async function chatJson<T>({
  system,
  user,
  responseSchema,
  model = "gpt-4o-mini",
  temperature = 0,
  usage,
}: ChatJsonArgs): Promise<T> {
  const response = await limit(() =>
    withRetry(() =>
      getClient().chat.completions.create({
        model,
        temperature,
        store: false,
        messages: [
          { role: "system", content: system },
          { role: "user", content: user },
        ],
        response_format: {
          type: "json_schema",
          json_schema: responseSchema,
        },
      }),
    ),
  );

  recordUsage(usage, response.usage as OpenAIUsage | undefined);

  const choice = response.choices[0];
  const refusal = choice?.message?.refusal;
  if (refusal) {
    throw new Error(`Model refused: ${refusal}`);
  }
  const content = choice?.message?.content;
  if (!content) {
    throw new Error("Model returned no content");
  }
  return JSON.parse(content) as T;
}
