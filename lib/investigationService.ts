// Server-side bridge contract. Never import this module into a client component.
import { createHmac } from "node:crypto";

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
