import NextAuth from "next-auth";
import GitHub from "next-auth/providers/github";
import { connectMongo } from "@/lib/mongo";
import { User } from "@/models/User";

export const { handlers, signIn, signOut, auth } = NextAuth({
  providers: [
    GitHub({
      clientId: process.env.AUTH_GITHUB_ID,
      clientSecret: process.env.AUTH_GITHUB_SECRET,
      // Default scope: public_repo only. Users who want private access click a
       // separate "Connect private repos" button which passes a wider scope at
       // signIn() time via authorizationParams. We then gate analyze/behavior
       // routes by owner/admin/push permission via lib/github.ts:checkRepoAccess.
       authorization: { params: { scope: "read:user user:email public_repo" } },
    }),
  ],
  session: { strategy: "jwt" },
  callbacks: {
    // Persist GitHub access token + numeric id on the JWT so route handlers can
    // call the GitHub API on the user's behalf without a second DB lookup.
    async jwt({ token, account, profile }) {
      if (account?.access_token) token.githubAccessToken = account.access_token;
      // Track whether token has private-repo scope so the UI can show the
      // "upgrade" CTA when missing.
      if (account?.scope) {
        const scopes = account.scope.split(/[\s,]+/);
        (token as Record<string, unknown>).privateAccess = scopes.includes("repo");
      }
      if (profile?.id) {
        token.githubId =
          typeof profile.id === "number" ? profile.id : Number(profile.id);
      }
      // Cache profile bits on the JWT during sign-in so we can upsert User
      // even on a later call when `profile` is no longer present.
      if (profile) {
        const p = profile as {
          login?: string;
          avatar_url?: string;
          email?: string | null;
          name?: string | null;
        };
        if (p.login) (token as Record<string, unknown>).githubLogin = p.login;
        if (p.avatar_url)
          (token as Record<string, unknown>).githubAvatar = p.avatar_url;
        if (p.email !== undefined)
          (token as Record<string, unknown>).githubEmail = p.email;
        if (p.name !== undefined)
          (token as Record<string, unknown>).githubName = p.name;
      }
      // Upsert User on every call until userId is set. Handles Mongo cold-start
      // failures: first sign-in may fail, next request retries silently.
      if (token.githubId && !token.userId) {
        try {
          await connectMongo();
          const t = token as Record<string, unknown>;
          const userDoc = await User.findOneAndUpdate(
            { githubId: token.githubId },
            {
              $set: {
                email: (t.githubEmail as string | null | undefined) ?? null,
                name: (t.githubName as string | null | undefined) ?? null,
                login: (t.githubLogin as string | null | undefined) ?? null,
                avatarUrl:
                  (t.githubAvatar as string | null | undefined) ?? null,
              },
            },
            { upsert: true, new: true },
          );
          token.userId = userDoc._id.toString();
        } catch {
          // swallow — retry on next request
        }
      }
      return token;
    },
    async session({ session, token }) {
      if (token.userId) session.user.id = token.userId as string;
      if (token.githubId)
        (session.user as { githubId?: number }).githubId =
          token.githubId as number;
      const tLogin = (token as Record<string, unknown>).githubLogin;
      if (typeof tLogin === "string") {
        (session.user as { githubLogin?: string }).githubLogin = tLogin;
      }
      const priv = (token as Record<string, unknown>).privateAccess;
      (session as { privateAccess?: boolean }).privateAccess = priv === true;
      // Expose access token on session so server route handlers can call the
      // GitHub API as the user. Only the user themselves ever sees this value —
      // the session cookie is a JWE that no one else can decrypt.
      if (token.githubAccessToken)
        (session as { githubAccessToken?: string }).githubAccessToken =
          token.githubAccessToken as string;
      return session;
    },
  },
});

declare module "next-auth" {
  interface Session {
    user: {
      id?: string;
      githubId?: number;
      githubLogin?: string;
      name?: string | null;
      email?: string | null;
      image?: string | null;
    };
    privateAccess?: boolean;
  }
}

declare module "@auth/core/jwt" {
  interface JWT {
    githubAccessToken?: string;
    githubId?: number;
    userId?: string;
  }
}
