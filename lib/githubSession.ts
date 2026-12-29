// Server-side only: never serialize an OAuth credential into a Session.
import { getToken } from "next-auth/jwt";

/** Recover the provider token from the same encrypted cookie as Auth.js.
 * Call only after auth() has authenticated the request and resolved a user ID.
 * Do not read Authorization headers or fall back to a server-wide PAT.
 */
export async function githubAccessToken(request: Request, userId: string): Promise<string | null> {
  const secret = process.env.AUTH_SECRET ?? process.env.NEXTAUTH_SECRET;
  if (!secret || !userId) return null;
  try {
    const secureCookie = new URL(process.env.AUTH_URL ?? process.env.NEXTAUTH_URL ?? request.url).protocol === "https:";
    const token = await getToken({
      req: { headers: new Headers({ cookie: request.headers.get("cookie") ?? "" }) },
      secret, secureCookie,
    });
    return token?.userId === userId && typeof token.githubAccessToken === "string" && token.githubAccessToken
      ? token.githubAccessToken : null;
  } catch {
    return null;
  }
}
