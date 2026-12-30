// Server-side composition root. When the PostgreSQL implementation passes
// its migration and integration gates, swap the adapter here, not OAuth.
import { connectMongo } from "@/lib/mongo";
import { User } from "@/models/User";
import { createMongoIdentityStore } from "@/lib/mongoIdentityStore";

export const identityStore = createMongoIdentityStore({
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
