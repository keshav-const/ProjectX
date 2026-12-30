// Development-only HTTPS tunnel target. Never expose Next.js or FastAPI directly.
import { createServer } from "node:http";
import { pathToFileURL } from "node:url";

const PATH = "/api/github/webhook";
const LIMIT = 256 * 1024;
const ACK = "Delivery received.";
const REFUSALS = new Set([400, 403, 409, 413, 415, 422, 503]);

function reply(res, status, detail) {
  if (res.destroyed || res.writableEnded) return;
  res.writeHead(status, {
    "Content-Type": "application/json",
    "Cache-Control": "no-store",
    "Connection": "close",
  });
  res.end(JSON.stringify({ detail }));
}

function readBounded(req) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    let size = 0;
    const cleanup = () => {
      clearTimeout(timer);
      req.off("data", data);
      req.off("end", end);
      req.off("error", error);
      req.off("aborted", aborted);
    };
    const data = (chunk) => {
      size += chunk.length;
      if (size > LIMIT) {
        req.pause();
        cleanup();
        // Do not drain or buffer an attacker-controlled oversized body.
        resolve(null);
      } else chunks.push(chunk);
    };
    const end = () => { cleanup(); resolve(Buffer.concat(chunks)); };
    const error = () => { cleanup(); reject(new Error("Request unreadable")); };
    const aborted = () => error();
    const timer = setTimeout(() => { req.pause(); error(); }, 8000);
    req.on("data", data);
    req.once("end", end);
    req.once("error", error);
    req.once("aborted", aborted);
  });
}

async function validAcknowledgement(result) {
  if (result.headers.get("content-type")?.split(";")[0] !== "application/json" || !result.body) {
    if (result.body) await result.body.cancel();
    return false;
  }
  const reader = result.body.getReader();
  let size = 0;
  const chunks = [];
  try {
    for (;;) {
      const item = await reader.read();
      if (item.done) break;
      size += item.value.byteLength;
      if (size > 1024) { await reader.cancel(); return false; }
      chunks.push(item.value);
    }
    const body = JSON.parse(Buffer.concat(chunks).toString("utf8"));
    return body?.detail === ACK && Object.keys(body).length === 1;
  } catch {
    return false;
  } finally {
    reader.releaseLock();
  }
}

export function createWebhookRelay({ upstreamPort = 3000, send = fetch } = {}) {
  if (!Number.isInteger(upstreamPort) || upstreamPort < 1 || upstreamPort > 65535) {
    throw new Error("Invalid local Next.js port");
  }
  const upstream = `http://127.0.0.1:${upstreamPort}${PATH}`;
  let active = 0;
  return createServer({
    maxHeaderSize: 8192,
    requestTimeout: 10000,
    headersTimeout: 5000,
    keepAliveTimeout: 1000,
    connectionsCheckingInterval: 1000,
  }, async (req, res) => {
    // An early refused or interrupted request must not crash the relay.
    req.on("error", () => {});
    // No path rewrite, health, OAuth, job API, generic reverse proxy, or query.
    if (req.url !== PATH) return reply(res, 404, "Not found.");
    if (req.method !== "POST") {
      res.setHeader("Allow", "POST");
      return reply(res, 405, "POST required.");
    }
    const signature = req.headers["x-hub-signature-256"];
    const delivery = req.headers["x-github-delivery"];
    const event = req.headers["x-github-event"];
    if (typeof signature !== "string" || !/^sha256=[a-f0-9]{64}$/.test(signature))
      return reply(res, 403, "Invalid webhook signature.");
    if (typeof delivery !== "string" || !/^[A-Za-z0-9_-]{1,128}$/.test(delivery) ||
        typeof event !== "string" || !/^[a-z_]{1,64}$/.test(event))
      return reply(res, 400, "Invalid webhook headers.");
    if (req.headers["content-type"]?.split(";")[0].trim().toLowerCase() !== "application/json")
      return reply(res, 415, "JSON required.");
    const length = req.headers["content-length"];
    if (length !== undefined && (!/^\d+$/.test(length) || Number(length) > LIMIT))
      return reply(res, 413, "Request too large.");
    if (active >= 8) return reply(res, 503, "Webhook relay busy.");
    active++;
    try {
      const body = await readBounded(req);
      if (body === null) return reply(res, 413, "Request too large.");
      // Byte-for-byte forwarding, with only the signed delivery's headers.
      const result = await send(upstream, {
        method: "POST",
        body,
        headers: {
          "Content-Type": "application/json",
          "X-Hub-Signature-256": signature,
          "X-GitHub-Delivery": delivery,
          "X-GitHub-Event": event,
        },
        redirect: "error",
        signal: AbortSignal.timeout(8000),
      });
      if (result.status === 202) {
        if (await validAcknowledgement(result)) return reply(res, 202, ACK);
        return reply(res, 503, "Webhook ingress unavailable.");
      }
      if (result.body) await result.body.cancel();
      return reply(res, REFUSALS.has(result.status) ? result.status : 503, "Delivery refused.");
    } catch {
      return reply(res, 503, "Webhook ingress unavailable.");
    } finally {
      active--;
    }
  });
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const port = Number(process.env.PROJECTX_RELAY_PORT ?? "8787");
  const upstreamPort = Number(process.env.PROJECTX_WEB_PORT ?? "3000");
  if (!Number.isInteger(port) || port < 1 || port > 65535 || port === upstreamPort)
    throw new Error("Invalid relay port");
  createWebhookRelay({ upstreamPort }).listen(port, "127.0.0.1", () => {
    console.log(`Webhook-only relay listening at http://127.0.0.1:${port}${PATH}`);
  });
}
