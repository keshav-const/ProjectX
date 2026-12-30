// Only the owner of the explicit hosted acceptance instance can inspect their
// persisted identity. No credentials, provider payloads or other users' data.
import { auth } from "@/auth";
import { githubIdentityAllowed, hostedAcceptance } from "@/lib/authIdentity";
import { connectMongo } from "@/lib/mongo";
import { User } from "@/models/User";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
const reply = (body: object, status: number) =>
  Response.json(body, { status, headers: { "Cache-Control": "no-store" } });

export async function GET() {
  if (!hostedAcceptance()) return reply({ detail: "Not found." }, 404);
  const session = await auth();
  const owner = session?.user?.id, githubId = session?.user?.githubId;
  if (!owner || !/^[a-f0-9]{24}$/.test(owner) || !githubIdentityAllowed(githubId))
    return reply({ detail: "Resolved owner sign-in required." }, 401);
  try {
    await connectMongo();
    const [row, count, indexes] = await Promise.all([
      User.findOne({ _id: owner, githubId }).select("_id").lean(),
      User.countDocuments({ githubId }),
      User.collection.indexes(),
    ]);
    const unique = indexes.some(i => i.unique === true && i.key.githubId === 1 && Object.keys(i.key).length === 1);
    if (!row || count !== 1 || !unique)
      return reply({ detail: "Persisted identity verification failed." }, 409);
    return reply({ persisted: true, uniqueGithubIdentity: true, ownerId: owner }, 200);
  } catch {
    return reply({ detail: "Identity database verification unavailable." }, 503);
  }
}
