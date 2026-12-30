// Server-only GitHub claim validation; never infer identity from a login or email.
export function numericGithubId(value: unknown): number | null {
  if (typeof value === "string" && !/^[1-9][0-9]*$/.test(value)) return null;
  if (typeof value !== "number" && typeof value !== "string") return null;
  const id = Number(value);
  return Number.isSafeInteger(id) && id > 0 ? id : null;
}

export function githubOAuthIdentity(accountId: unknown, profileId: unknown): number | null {
  const account = numericGithubId(accountId);
  const profile = numericGithubId(profileId);
  return account !== null && account === profile ? account : null;
}

export function hostedAcceptance(env: NodeJS.ProcessEnv = process.env): boolean {
  return env.PROJECTX_HOSTED_ACCEPTANCE === "1";
}

export function githubIdentityAllowed(id: unknown, env: NodeJS.ProcessEnv = process.env): boolean {
  const actual = numericGithubId(id);
  if (actual === null) return false;
  if (!hostedAcceptance(env)) return true;
  // The hosted development acceptance instance is restricted to one immutable provider ID.
  const allowed = numericGithubId(env.PROJECTX_ACCEPTANCE_OWNER_GITHUB_ID);
  return allowed !== null && actual === allowed;
}

// The acceptance app only needs identity/email, not OAuth repository access.
export function githubScopeAllowed(scope: unknown, env: NodeJS.ProcessEnv = process.env): boolean {
  if (!hostedAcceptance(env)) return true;
  if (typeof scope !== "string") return false;
  return scope.split(/[\s,]+/).filter(Boolean).every(s => s === "read:user" || s === "user:email");
}
