import { readFileSync } from "node:fs";
import { Pool, type PoolConfig } from "pg";
import type { IdentityStore } from "./identityStore";

export function identityConfig(input: string): PoolConfig {
  try {
    const url = new URL(input);
    const host = url.hostname.replace(/^\[|\]$/g, "");
    const local = ["localhost", "127.0.0.1", "::1"].includes(host);
    const mode = url.searchParams.get("sslmode");
    if (!["postgres:", "postgresql:"].includes(url.protocol) || !host || !url.username ||
        !/^\/[a-zA-Z0-9_-]+$/.test(url.pathname) || url.hash || /[,/%]/.test(host) ||
        url.searchParams.size !== 1 || !(mode === "verify-full" || (local && mode === "disable")))
      throw new Error();
    const ca = host.toLowerCase().endsWith(".pooler.supabase.com")
      ? readFileSync("database/supabase-root-2021.crt", "utf8") : undefined;
    return {
      host, database: url.pathname.slice(1), user: decodeURIComponent(url.username),
      password: decodeURIComponent(url.password), port: Number(url.port || 5432),
      ssl: mode === "verify-full" ? { rejectUnauthorized: true, ...(ca ? { ca } : {}) } : false,
      max: 4, connectionTimeoutMillis: 5000, statement_timeout: 5000, idleTimeoutMillis: 10000,
    };
  } catch { throw new Error("Invalid PostgreSQL identity configuration"); }
}

export function createPostgresIdentityStore(pool: () => Pick<Pool, "query">): IdentityStore {
  const isOwnerId = (value: unknown): value is string =>
    typeof value === "string" && /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(value);
  const valid = (id: number) => Number.isSafeInteger(id) && id > 0;
  return {
    isOwnerId,
    async resolve(githubId, profile) {
      if (!valid(githubId)) throw new Error("Invalid provider identity");
      const { rows } = await pool().query(
        `INSERT INTO projectx.users (github_id,login,name,email,avatar_url)
         VALUES ($1,$2,$3,$4,$5)
         ON CONFLICT (github_id) DO UPDATE SET login=EXCLUDED.login, name=EXCLUDED.name,
           email=EXCLUDED.email, avatar_url=EXCLUDED.avatar_url, updated_at=now()
         RETURNING id`,
        [githubId, profile.login, profile.name, profile.email, profile.avatarUrl]);
      if (!isOwnerId(rows[0]?.id)) throw new Error("Missing persisted identity");
      return rows[0].id;
    },
    async verify(ownerId, githubId) {
      if (!isOwnerId(ownerId) || !valid(githubId)) return false;
      const { rows } = await pool().query(
        `SELECT count(*) = 1 AND bool_and(id=$1::uuid) AND EXISTS (
           SELECT 1 FROM pg_catalog.pg_constraint c JOIN pg_catalog.pg_attribute a
             ON a.attrelid=c.conrelid AND c.conkey=ARRAY[a.attnum]
           WHERE c.conrelid='projectx.users'::regclass AND c.contype='u'
             AND c.convalidated AND a.attname='github_id'
         ) AS verified FROM projectx.users WHERE github_id=$2`, [ownerId,githubId]);
      return rows[0]?.verified === true;
    },
  };
}

let pool: Pool | undefined;
export const postgresIdentityStore = createPostgresIdentityStore(() => {
  if (!pool) {
    pool = new Pool(identityConfig(process.env.PROJECTX_IDENTITY_DATABASE_URL ?? ""));
    pool.on("error", () => console.error("Idle identity connection lost"));
  }
  return pool;
});
