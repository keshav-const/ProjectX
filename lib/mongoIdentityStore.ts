import type { GitHubIdentityProfile, IdentityStore } from "./identityStore";

// Only the small Mongo-specific persistence operations are injected for tests.
// No in-memory or fallback production identity store is permitted.
export interface MongoIdentityOperations {
  initialize(): Promise<void>;
  update(githubId: number, profile: GitHubIdentityProfile, upsert: boolean): Promise<string | null>;
  inspect(ownerId: string, githubId: number): Promise<{
    matched: boolean;
    count: number;
    uniqueIndex: boolean;
  }>;
}

export function createMongoIdentityStore(operations: MongoIdentityOperations): IdentityStore {
  const isOwnerId = (value: unknown): value is string =>
    typeof value === "string" && /^[a-f0-9]{24}$/.test(value);

  return {
    isOwnerId,
    async resolve(githubId, profile) {
      await operations.initialize();
      let ownerId;
      try {
        ownerId = await operations.update(githubId, profile, true);
      } catch (error) {
        // A concurrent first login can win the unique githubId insert.
        // Resolve that same user's row without attempting another insert.
        if ((error as { code?: number })?.code !== 11000) throw error;
        ownerId = await operations.update(githubId, profile, false);
      }
      if (!isOwnerId(ownerId)) throw new Error("Missing persisted identity");
      return ownerId;
    },
    async verify(ownerId, githubId) {
      if (!isOwnerId(ownerId)) return false;
      const proof = await operations.inspect(ownerId, githubId);
      return proof.matched && proof.count === 1 && proof.uniqueIndex;
    },
  };
}
