// Server-side bridge contract. Never import this module into a client component.
import { createHmac, timingSafeEqual } from "node:crypto";

export function signServiceIdentity(owner: string, secret: string, now = Math.floor(Date.now()/1000)) {
  if (!/^[A-Za-z0-9_-]{1,128}$/.test(owner) || Buffer.byteLength(secret) < 32) throw new Error("Invalid service identity configuration");
  const payload = Buffer.from(JSON.stringify({ sub: owner, aud: "projectx-investigation-v1", iat: now, exp: now+60 })).toString("base64url");
  return payload + "." + createHmac("sha256", secret).update(payload).digest("base64url");
}

export function serviceOrigin(input: string) {
  const url = new URL(input);
  if (url.username || url.password || url.search || url.hash || url.pathname !== "/" ||
      !(url.protocol === "https:" || (url.protocol === "http:" && ["127.0.0.1","localhost","[::1]"].includes(url.hostname)))) {
    throw new Error("Internal service URL must use HTTPS or loopback HTTP");
  }
  return url.origin;
}

export function serviceRoute(parts: string[], method: string, query: URLSearchParams): string | null {
  if (parts.length === 0 && ["GET","POST"].includes(method)) return "/v1/jobs";
  if (parts[0] === "github" && method === "GET") {
    if (parts.length === 1) return "/v1/github/inbox";
    if (parts.length === 3 && /^[A-Za-z0-9_-]{1,128}$/.test(parts[1]) && parts[2] === "context") {
      const q = query.get("q"), role = query.get("role") ?? "head";
      if (!q || q.length > 120 || !["base","head"].includes(role)) return null;
      return "/v1/github/inbox/" + parts[1] + "/context?" + new URLSearchParams({q,role});
    }
    return null;
  }
  if (!/^[a-f0-9]{32}$/.test(parts[0] ?? "")) return null;
  const root = "/v1/jobs/" + parts[0];
  if (parts.length === 1 && method === "GET") return root;
  if (parts.length !== 2) return null;
  const action = parts[1];
  if (method === "POST" && ["cancel","retry"].includes(action)) return root+"/"+action;
  if (method === "GET" && ["artifact","events","stream"].includes(action)) {
    const after = query.get("after");
    if (after !== null && !/^[0-9]{1,18}$/.test(after)) return null;
    return root+"/"+action + (after !== null && action !== "artifact" ? "?after="+after : "");
  }
  return null;
}

// Narrow public webhook ingress, independent of browser/OAuth sessions.
const MAX_BODY = 256 * 1024;
const response = (detail: string, status: number) =>
  Response.json({detail}, {status, headers: {"Cache-Control":"no-store"}});

export async function forwardGithubWebhook(
  request: Request,
  config: { service?: string; secret?: string },
  send: typeof fetch = fetch,
): Promise<Response> {
  if (!config.service || !config.secret || Buffer.byteLength(config.secret)<32)
    return response("GitHub webhook ingress unavailable.", 503);
  let origin: string;
  try { origin = serviceOrigin(config.service); }
  catch { return response("GitHub webhook ingress unavailable.",503); }
  const signature = request.headers.get("x-hub-signature-256") ?? "";
  const delivery = request.headers.get("x-github-delivery") ?? "";
  const event = request.headers.get("x-github-event") ?? "";
  if (!/^sha256=[a-f0-9]{64}$/.test(signature)) return response("Invalid webhook signature.",403);
  if (!/^[A-Za-z0-9_-]{1,128}$/.test(delivery) || !/^[a-z_]{1,64}$/.test(event))
    return response("Invalid webhook headers.",400);
  if (request.headers.get("content-type")?.split(";")[0].trim().toLowerCase() !== "application/json")
    return response("JSON required.",415);
  const reader = request.body?.getReader();
  if (!reader) return response("Request body required.",400);
  const chunks: Uint8Array[] = []; let size=0;
  try {
    for (;;) {
      const item=await reader.read(); if(item.done) break;
      size+=item.value.byteLength;
      if(size>MAX_BODY) { await reader.cancel(); return response("Request too large.",413); }
      chunks.push(item.value);
    }
  } catch { return response("Request body unreadable.",400); }
  finally { reader.releaseLock(); }
  const body=Buffer.concat(chunks);
  const expected = createHmac("sha256",config.secret).update(body).digest();
  if (!timingSafeEqual(expected,Buffer.from(signature.slice(7),"hex")))
    return response("Invalid webhook signature.",403);
  try {
    // Forward the exact signed bytes, not parsed/re-serialized JSON.
    const result = await send(origin+"/v1/github/webhook",{
      method:"POST",body:new Uint8Array(body),headers:{
        "Content-Type":"application/json","X-Hub-Signature-256":signature,
        "X-GitHub-Delivery":delivery,"X-GitHub-Event":event,
      },redirect:"error",cache:"no-store",signal:AbortSignal.any([request.signal,AbortSignal.timeout(8000)]),
    });
    // The public endpoint never returns internal metadata, titles or errors.
    if (result.body) await result.body.cancel();
    if (result.status===202) return response("Delivery received.",202);
    if ([400,403,409,413,415,422].includes(result.status)) return response("Delivery refused.",result.status);
    return response("GitHub webhook ingress unavailable.",503);
  } catch { return response("GitHub webhook ingress unavailable.",503); }
}
