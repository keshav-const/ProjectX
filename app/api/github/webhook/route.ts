import { forwardGithubWebhook } from "@/lib/investigationService";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export function POST(request: Request) {
  return forwardGithubWebhook(request, {
    service: process.env.PROJECTX_SERVICE_URL,
    secret: process.env.PROJECTX_GITHUB_WEBHOOK_SECRET,
  });
}
