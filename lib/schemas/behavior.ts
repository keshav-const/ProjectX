export type InsightSeverity = "info" | "concern" | "alert";

export interface BehaviorInsight {
  title: string;
  finding: string;
  why: string;
  recommendation: string;
  severity: InsightSeverity;
}

export interface BehaviorAnalysis {
  summary: string;
  insights: BehaviorInsight[];
}

export const behaviorAnalysisSchema = {
  name: "behavior_analysis",
  strict: true,
  schema: {
    type: "object",
    additionalProperties: false,
    required: ["summary", "insights"],
    properties: {
      summary: { type: "string" },
      insights: {
        type: "array",
        items: {
          type: "object",
          additionalProperties: false,
          required: ["title", "finding", "why", "recommendation", "severity"],
          properties: {
            title: { type: "string" },
            finding: { type: "string" },
            why: { type: "string" },
            recommendation: { type: "string" },
            severity: { type: "string", enum: ["info", "concern", "alert"] },
          },
        },
      },
    },
  },
} as const;
