// Application identity persistence boundary. Call only after authenticating
// the provider identity; a provider token or an untrusted browser ID is not
// proof that an application user exists.
export interface GitHubIdentityProfile {
  email: string | null;
  name: string | null;
  login: string | null;
  avatarUrl: string | null;
}

export interface IdentityStore {
  resolve(githubId: number, profile: GitHubIdentityProfile): Promise<string>;
  isOwnerId(value: unknown): value is string;
  verify(ownerId: string, githubId: number): Promise<boolean>;
}
