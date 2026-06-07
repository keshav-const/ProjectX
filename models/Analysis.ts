import mongoose, { Schema, model, models, type InferSchemaType } from "mongoose";

// Strings default to "" — Mongoose `required: true` rejects empty strings, but
// the AI legitimately returns "" when a field doesn't apply (e.g., no clean
// drop-in fix). OpenAI strict JSON schema is the real source of truth for shape;
// Mongoose here just enforces enums and the array of strings.
const IssueSchema = new Schema(
  {
    filePath: { type: String, default: "" },
    lineStart: { type: Number, default: 0 },
    lineEnd: { type: Number, default: 0 },
    category: {
      type: String,
      enum: ["cleanCode", "performance", "security", "testing", "architecture"],
      required: true,
    },
    severity: {
      type: String,
      enum: ["low", "medium", "high", "critical"],
      required: true,
    },
    title: { type: String, default: "" },
    currentCode: { type: String, default: "" },
    rootCause: { type: String, default: "" },
    causeAnalysis: { type: String, default: "" },
    impact: { type: String, default: "" },
    fixSteps: { type: [String], default: [] },
    suggestedCode: { type: String, default: "" },
    effortMinutes: { type: Number, default: 0 },
  },
  { _id: false },
);

const ScoresSchema = new Schema(
  {
    overall: { type: Number, required: true },
    cleanCode: { type: Number, required: true },
    performance: { type: Number, required: true },
    security: { type: Number, required: true },
    testing: { type: Number, required: true },
    architecture: { type: Number, required: true },
  },
  { _id: false },
);

const FileAgentRunSchema = new Schema(
  {
    filePath: { type: String, required: true },
    category: {
      type: String,
      enum: ["cleanCode", "performance", "security", "testing", "architecture"],
      required: true,
    },
    chunkLineStart: { type: Number, required: true },
    chunkLineEnd: { type: Number, required: true },
    score: { type: Number, required: true },
    error: { type: String, default: null },
  },
  { _id: false },
);

const FileRefSchema = new Schema(
  {
    path: { type: String, required: true },
    size: { type: Number, required: true },
  },
  { _id: false },
);

const SkippedSchema = new Schema(
  {
    path: { type: String, required: true },
    reason: { type: String, required: true },
  },
  { _id: false },
);

const TokenUsageSchema = new Schema(
  {
    prompt: { type: Number, default: 0 },
    completion: { type: Number, default: 0 },
    total: { type: Number, default: 0 },
    cachedPrompt: { type: Number, default: 0 },
  },
  { _id: false },
);

const AnalysisSchema = new Schema(
  {
    repoId: {
      type: Schema.Types.ObjectId,
      ref: "Repo",
      required: true,
      index: true,
    },
    branch: { type: String, required: true },
    analysisType: {
      type: String,
      enum: ["full", "diff"],
      default: "full",
      index: true,
    },
    baseSha: { type: String, default: null },
    headSha: { type: String, default: null },
    baseLabel: { type: String, default: null }, // ref the user typed (e.g., "main")
    headLabel: { type: String, default: null },
    filesAnalyzed: { type: [FileRefSchema], required: true },
    filesSkipped: { type: [SkippedSchema], required: true },
    scores: { type: ScoresSchema, required: true },
    issues: { type: [IssueSchema], required: true },
    perFileRuns: { type: [FileAgentRunSchema], default: [] },
    tokenUsage: {
      type: TokenUsageSchema,
      default: () => ({ prompt: 0, completion: 0, total: 0, cachedPrompt: 0 }),
    },
  },
  { timestamps: true },
);

AnalysisSchema.index({ repoId: 1, createdAt: -1 });

export type AnalysisDoc = InferSchemaType<typeof AnalysisSchema> & {
  _id: mongoose.Types.ObjectId;
  createdAt: Date;
  updatedAt: Date;
};

export const Analysis =
  (models.Analysis as mongoose.Model<AnalysisDoc>) ||
  model<AnalysisDoc>("Analysis", AnalysisSchema);
