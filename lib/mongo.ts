import mongoose, { Mongoose } from "mongoose";

// Why cache: Next.js dev hot-reload re-imports modules, naive code creates a new
// Mongo connection per request and exhausts the Atlas connection pool. Pin one
// cached connection (and its in-flight promise) on globalThis so repeated imports
// share it.

interface MongoCache {
  conn: Mongoose | null;
  promise: Promise<Mongoose> | null;
}

const globalForMongo = globalThis as unknown as { _mongoCache?: MongoCache };
const cache: MongoCache =
  globalForMongo._mongoCache ?? { conn: null, promise: null };
globalForMongo._mongoCache = cache;

export async function connectMongo(): Promise<Mongoose> {
  if (cache.conn) return cache.conn;
  const uri = process.env.MONGO_URI ?? process.env.MONGODB_URI;
  if (!uri) {
    throw new Error("MONGO_URI (or MONGODB_URI) not set in .env.local");
  }
  if (!cache.promise) {
    cache.promise = mongoose.connect(uri, {
      bufferCommands: false,
      serverSelectionTimeoutMS: 5000, // fail fast — don't block OAuth callbacks
    });
    // If the promise rejects, clear it so next call retries instead of caching failure.
    cache.promise.catch(() => {
      cache.promise = null;
    });
  }
  cache.conn = await cache.promise;
  return cache.conn;
}
