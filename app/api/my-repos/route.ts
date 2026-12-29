import { auth } from "@/auth";
import { githubAccessToken } from "@/lib/githubSession";
import { listMyRepos, GitHubError } from "@/lib/github";

export const runtime = "nodejs";

export async function GET(request: Request) {
  const session = await auth();
  if (!session?.user?.id) {
    return Response.json({ error: "Not authenticated." }, { status: 401 });
  }
  const accessToken = await githubAccessToken(request, session.user.id);
  if (!accessToken) {
    return Response.json(
      { error: "No GitHub access token on session." },
      { status: 401 },
    );
  }

  try {
    const repos = await listMyRepos({ accessToken });
    return Response.json({ repos });
  } catch (err) {
    if (err instanceof GitHubError) {
      return Response.json({ error: err.message }, { status: err.status ?? 502 });
    }
    const msg = err instanceof Error ? err.message : "Unknown error";
    return Response.json({ error: msg }, { status: 500 });
  }
}
