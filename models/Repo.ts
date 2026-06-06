import mongoose, { Schema, model, models, type InferSchemaType } from "mongoose";

// Cached per-repo behavior report. Invalidated by latest commit sha or 24h TTL.
const BehaviorCacheSchema = new Schema(
  {
    generatedAt: { type: Date, required: true },
    latestSha: { type: String, required: true },
    contributorCount: { type: Number, required: true },
    // Raw JSON of the full RepoBehaviorReport — schema-less for fast iteration.
    report: { type: Schema.Types.Mixed, required: true },
  },
  { _id: false },
);

const RepoSchema = new Schema(
  {
    userId: {
      type: Schema.Types.ObjectId,
      ref: "User",
      default: null,
      index: true,
    },
    githubUrl: { type: String, required: true, index: true },
    owner: { type: String, required: true },
    repoName: { type: String, required: true },
    defaultBranch: { type: String, required: true },
    isPrivate: { type: Boolean, default: false },
    lastAnalyzedAt: { type: Date, default: null },
    behaviorCache: { type: BehaviorCacheSchema, default: null },
  },
  { timestamps: true },
);

// Composite uniqueness: same repo URL can exist once per user (null userId
// for pre-auth records is allowed via sparse index — Mongo treats nulls distinct).
RepoSchema.index({ userId: 1, githubUrl: 1 }, { unique: true });

export type RepoDoc = InferSchemaType<typeof RepoSchema> & {
  _id: mongoose.Types.ObjectId;
};

export const Repo =
  (models.Repo as mongoose.Model<RepoDoc>) ||
  model<RepoDoc>("Repo", RepoSchema);
