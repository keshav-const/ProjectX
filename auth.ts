import NextAuth from "next-auth";
import GitHub from "next-auth/providers/github";
import { connectMongo } from "@/lib/mongo";
import { User } from "@/models/User";
import { githubOAuthIdentity, githubIdentityAllowed, hostedAcceptance, githubScopeAllowed } from "@/lib/authIdentity";

export const { handlers, signIn, signOut, auth } = NextAuth({
  providers: [
    GitHub({
      clientId: process.env.AUTH_GITHUB_ID,
      clientSecret: process.env.AUTH_GITHUB_SECRET,
      // Default scope: public_repo only. Users who want private access click a
       // separate "Connect private repos" button which passes a wider scope at
       // signIn() time via authorizationParams. We then gate analyze/behavior
       // routes by owner/admin/push permission via lib/github.ts:checkRepoAccess.
       authorization: { params: { scope: hostedAcceptance() ? "read:user user:email" : "read:user user:email public_repo" } },
    }),
  ],
  session: { strategy: "jwt" },
  callbacks: {
    async signIn({ account, profile }) {
      if (account?.provider !== "github") return false;
      const id = githubOAuthIdentity(account.providerAccountId, profile?.id);
      return id !== null && githubIdentityAllowed(id) && githubScopeAllowed(account.scope);
    },
    // Persist GitHub access token + numeric id on the JWT so route handlers can
    // call the GitHub API on the user's behalf without a second DB lookup.
    async jwt({ token, account, profile }) {
      if (account) {
        // The provider account and verified OAuth profile must refer to the same
        // immutable GitHub identity. A fresh login must re-resolve the Mongo ID.
        const id = githubOAuthIdentity(account.providerAccountId, profile?.id);
        if (account.provider !== "github" || id === null || !githubIdentityAllowed(id) || !githubScopeAllowed(account.scope) || !account.access_token)
          return null;
        token.githubId = id;
        token.githubAccessToken = account.access_token;
        delete token.userId;
        (token as Record<string, unknown>).privateAccess = (account.scope ?? "").split(/[\s,]+/).includes("repo");
      }
      if (hostedAcceptance() && !githubIdentityAllowed(token.githubId)) return null;
      if (profile) {
        const p = profile as {
          login?: string; avatar_url?: string; email?: string | null; name?: string | null;
        };
        const t = token as Record<string, unknown>;
        t.githubLogin = p.login ?? null;
        t.githubAvatar = p.avatar_url ?? null;
        t.githubEmail = p.email ?? null;
        t.githubName = p.name ?? null;
      }
      // Never issue a newly authenticated application identity until Mongo has
      // persisted the profile under its unique immutable provider ID.
      if (token.githubId && !token.userId) {
        try {
          await connectMongo();
          await User.init(); // ensure unique githubId index before concurrent upserts
          const t = token as Record<string, unknown>;
          const update = { $set: {
            email: (t.githubEmail as string | null | undefined) ?? null,
            name: (t.githubName as string | null | undefined) ?? null,
            login: (t.githubLogin as string | null | undefined) ?? null,
            avatarUrl: (t.githubAvatar as string | null | undefined) ?? null,
          }};
          let userDoc;
          try {
            userDoc = await User.findOneAndUpdate({ githubId: token.githubId }, update,
              { upsert: true, new: true, runValidators: true });
          } catch (error) {
            // If two first logins raced on the unique provider key, resolve the
            // winning row without inserting again. Never change its owner ID.
            if ((error as { code?: number })?.code !== 11000) throw error;
            userDoc = await User.findOneAndUpdate({ githubId: token.githubId }, update,
              { new: true, runValidators: true });
          }
          if (!userDoc) throw new Error("Missing persisted identity");
          token.userId = userDoc._id.toString();
        } catch {
          // Auth.js handles the callback failure; never log Mongo URIs or raw provider errors.
          throw new Error("GitHub identity persistence unavailable");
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
      // Provider credentials remain in the encrypted server session cookie.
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
