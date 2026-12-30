// Only the owner of the explicit hosted acceptance instance can inspect their
// persisted identity. No credentials, provider payloads or other users' data.
import { auth } from "@/auth";
import { githubIdentityAllowed, hostedAcceptance, numericGithubId } from "@/lib/authIdentity";
import { identityStore } from "@/lib/identityPersistence";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
const reply = (body: object, status: number) =>
  Response.json(body, { status, headers: { "Cache-Control": "no-store" } });

export async function GET() {
  if (!hostedAcceptance()) return reply({ detail: "Not found." }, 404);
  const session = await auth();
  const owner = session?.user?.id, githubId = numericGithubId(session?.user?.githubId);
  if (!identityStore.isOwnerId(owner) || githubId === null || !githubIdentityAllowed(githubId))
    return reply({ detail: "Resolved owner sign-in required." }, 401);
  try {
    if (!await identityStore.verify(owner, githubId))
      return reply({ detail: "Persisted identity verification failed." }, 409);
    return reply({ persisted: true, uniqueGithubIdentity: true, ownerId: owner }, 200);
  } catch {
    return reply({ detail: "Identity database verification unavailable." }, 503);
  }
}
