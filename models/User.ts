import mongoose, { Schema, model, models, type InferSchemaType } from "mongoose";

const UserSchema = new Schema(
  {
    githubId: { type: Number, required: true, unique: true, index: true },
    login: { type: String, default: null },
    name: { type: String, default: null },
    email: { type: String, default: null },
    avatarUrl: { type: String, default: null },
  },
  { timestamps: true },
);

export type UserDoc = InferSchemaType<typeof UserSchema> & {
  _id: mongoose.Types.ObjectId;
};

export const User =
  (models.User as mongoose.Model<UserDoc>) ||
  model<UserDoc>("User", UserSchema);
