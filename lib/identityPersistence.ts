import { postgresIdentityStore } from "@/lib/postgresIdentityStore";
import { connectMongo } from "@/lib/mongo";
import { User } from "@/models/User";
import { createMongoIdentityStore } from "@/lib/mongoIdentityStore";

const mongoIdentityStore = createMongoIdentityStore({
  async initialize() {
    await connectMongo();
    await User.init(); // ensure unique githubId index before concurrent upserts
  },
  async update(githubId, profile, upsert) {
    const user = await User.findOneAndUpdate(
      { githubId },
      { $set: profile },
      { upsert, new: true, runValidators: true },
    );
    return user?._id.toString() ?? null;
  },
  async inspect(ownerId, githubId) {
    await connectMongo();
    const [row, count, indexes] = await Promise.all([
      User.findOne({ _id: ownerId, githubId }).select("_id").lean(),
      User.countDocuments({ githubId }),
      User.collection.indexes(),
    ]);
    return {
      matched: !!row,
      count,
      uniqueIndex: indexes.some(i =>
        i.unique === true && i.key.githubId === 1 && Object.keys(i.key).length === 1),
    };
  },
});

function selectIdentityStore() {
  const backend = process.env.PROJECTX_PERSISTENCE ?? "legacy";
  if (backend === "legacy") return mongoIdentityStore;
  if (backend === "postgres" && process.env.PROJECTX_HOSTED_ACCEPTANCE === "1")
    return postgresIdentityStore;
  throw new Error("Unsupported identity persistence profile");
}

export const identityStore = selectIdentityStore();
