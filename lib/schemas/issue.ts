// The Rich Issue Schema — every agent in this project produces issues in this shape.
// Both a TypeScript type (for the rest of the app) AND a JSON schema (for OpenAI strict mode).
//
// OpenAI strict-mode rules we obey here:
// - additionalProperties: false on every object
// - every property listed in `required` (no optional fields at the schema level)
// - enums for restricted strings
// - no $ref / $defs / oneOf / anyOf
// - no `format` keyword

export type IssueCategory =
  | "cleanCode"
  | "performance"
  | "security"
  | "testing"
  | "architecture";

export type Severity = "low" | "medium" | "high" | "critical";

export interface Issue {
  filePath: string;
  lineStart: number;
  lineEnd: number;
  category: IssueCategory;
  severity: Severity;
  title: string;
  currentCode: string;
  rootCause: string;
  causeAnalysis: string;
  impact: string;
  fixSteps: string[];
  suggestedCode: string;
  effortMinutes: number;
}

export interface FileAnalysis {
  scores: {
    maintainability: number;
    performance: number;
    security: number;
  };
  issues: Issue[];
}

// ---- JSON schema for OpenAI structured output (strict mode) ----

const issueSchema = {
  type: "object",
  additionalProperties: false,
  required: [
    "filePath",
    "lineStart",
    "lineEnd",
    "category",
    "severity",
    "title",
    "currentCode",
    "rootCause",
    "causeAnalysis",
    "impact",
    "fixSteps",
    "suggestedCode",
    "effortMinutes",
  ],
  properties: {
    filePath: { type: "string" },
    lineStart: { type: "integer" },
    lineEnd: { type: "integer" },
    category: {
      type: "string",
      enum: ["cleanCode", "performance", "security", "testing", "architecture"],
    },
    severity: {
      type: "string",
      enum: ["low", "medium", "high", "critical"],
    },
    title: { type: "string" },
    currentCode: { type: "string" },
    rootCause: { type: "string" },
    causeAnalysis: { type: "string" },
    impact: { type: "string" },
    fixSteps: {
      type: "array",
      items: { type: "string" },
    },
    suggestedCode: { type: "string" },
    effortMinutes: { type: "integer" },
  },
} as const;

export const fileAnalysisSchema = {
  name: "file_analysis",
  strict: true,
  schema: {
    type: "object",
    additionalProperties: false,
    required: ["scores", "issues"],
    properties: {
      scores: {
        type: "object",
        additionalProperties: false,
        required: ["maintainability", "performance", "security"],
        properties: {
          maintainability: { type: "integer" },
          performance: { type: "integer" },
          security: { type: "integer" },
        },
      },
      issues: {
        type: "array",
        items: issueSchema,
      },
    },
  },
} as const;

// Per-agent (Phase 4): one specialist returns one score + issues only in its domain.
export interface AgentAnalysis {
  score: number;
  issues: Issue[];
}

export const agentAnalysisSchema = {
  name: "agent_analysis",
  strict: true,
  schema: {
    type: "object",
    additionalProperties: false,
    required: ["score", "issues"],
    properties: {
      score: { type: "integer" },
      issues: {
        type: "array",
        items: issueSchema,
      },
    },
  },
} as const;
