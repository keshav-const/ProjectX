import { auth } from "@/auth";
import { hostedAcceptance } from "@/lib/authIdentity";
import { serviceOrigin, serviceRoute, signServiceIdentity } from "@/lib/investigationService";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
type Context = { params: Promise<{path?: string[]}> };
const error = (message: string, status: number) => Response.json({detail:message},{status,headers:{"Cache-Control":"no-store"}});

async function proxy(request: Request, {params}: Context) {
  const session=await auth();
  if (!session?.user?.id) return error("Sign in to manage investigations.",401);
  if (hostedAcceptance() && request.method !== "GET") return error("Execution is disabled in hosted acceptance.",403);
  const parts=(await params).path ?? [];
  const path=serviceRoute(parts,request.method,new URL(request.url).searchParams);
  if (!path) return error("Unknown investigation operation.",404);
  const service=process.env.PROJECTX_SERVICE_URL, secret=process.env.PROJECTX_SERVICE_SECRET;
  if (!service || !secret) return error("Investigation service is not configured.",503);
  let origin: string, token: string;
  try { origin=serviceOrigin(service); token=signServiceIdentity(session.user.id,secret); }
  catch { return error("Investigation service configuration is invalid.",503); }
  const headers = new Headers({Authorization:"Bearer "+token,Accept:"application/json"});
  let body: string | undefined;
  if (request.method === "POST") {
    // Same-origin browser session is required for mutations; never trust an owner supplied by the client.
    const expected=process.env.PROJECTX_WEB_ORIGIN ?? new URL(request.url).origin;
    if (request.headers.get("origin")!==expected) return error("Cross-origin mutation refused.",403);
    if (parts.length===0) {
      const key=request.headers.get("idempotency-key");
      if (!key || !/^[A-Za-z0-9_-]{8,128}$/.test(key)) return error("Valid Idempotency-Key required.",400);
      if (request.headers.get("content-type")?.split(";")[0]!=="application/json") return error("JSON required.",415);
      const reader=request.body?.getReader(); let size=0; const chunks: Uint8Array[]=[];
      if (!reader) return error("JSON required.",400);
      try {
        for (;;) {
          const item=await reader.read(); if (item.done) break;
          size+=item.value.byteLength;
          if (size>4096) { await reader.cancel(); return error("Request too large.",413); }
          chunks.push(item.value);
        }
        body=Buffer.concat(chunks).toString("utf8");
      } finally { reader.releaseLock(); }
      headers.set("Content-Type","application/json"); headers.set("Idempotency-Key",key);
    }
  }
  const stream=parts[1]==="stream";
  if (stream) {
    headers.set("Accept","text/event-stream");
    const last=request.headers.get("last-event-id");
    if (last && /^[0-9]{1,18}$/.test(last)) headers.set("Last-Event-ID",last);
  }
  try {
    const result=await fetch(origin+path,{method:request.method,headers,body,cache:"no-store",redirect:"error",
      signal:AbortSignal.any([request.signal,AbortSignal.timeout(stream?25000:12000)])});
    const outgoing=new Headers({"Cache-Control":"no-store","Content-Type":result.headers.get("content-type")??"application/json"});
    const requestId=result.headers.get("x-request-id");
    if (requestId && /^[a-f0-9]{32}$/.test(requestId)) outgoing.set("X-Request-ID",requestId);
    const digest=result.headers.get("x-artifact-sha256");
    if (digest && /^[a-f0-9]{64}$/.test(digest)) outgoing.set("X-Artifact-SHA256",digest);
    if (stream) outgoing.set("X-Accel-Buffering","no");
    return new Response(result.body,{status:result.status,headers:outgoing});
  } catch { return error("Investigation service unavailable.",503); }
}
export const GET=proxy;
export const POST=proxy;
