import test from "node:test";
import assert from "node:assert/strict";
import { once } from "node:events";
import { createServer, request } from "node:http";
import { createWebhookRelay } from "../infra/dev/webhook-relay.mjs";

const PATH = "/api/github/webhook";
const headers = {
  "Content-Type": "application/json",
  "X-Hub-Signature-256": "sha256=" + "a".repeat(64),
  "X-GitHub-Delivery": "fixture-delivery",
  "X-GitHub-Event": "issues",
};
async function start(t, server) {
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  t.after(() => { server.closeAllConnections(); server.close(); });
  return server.address().port;
}

test("relay exposes only exact webhook POST and rejects invalid headers without upstream calls",async t=>{
  let calls=0;
  const port=await start(t,createWebhookRelay({send:async()=>{calls++;throw Error("unexpected")}}));
  const root="http://127.0.0.1:"+port;
  for(const path of ["/","/api/auth/session","/api/investigation-jobs","/v1/github/webhook",PATH+"?x=1",PATH+"/"])
    assert.equal((await fetch(root+path,{method:"POST",headers,body:"{}"})).status,404);
  assert.equal((await fetch(root+PATH)).status,405);
  assert.equal((await fetch(root+PATH,{method:"POST",body:"{}"})).status,403);
  assert.equal((await fetch(root+PATH,{method:"POST",headers:{...headers,"Content-Type":"text/plain"},body:"{}"})).status,415);
  assert.equal(calls,0);
});

test("relay forwards exact bytes and narrow headers; accepts only real 202 acknowledgement",async t=>{
  let received;
  let detail="Delivery received.";
  const upstreamPort=await start(t,createServer(async (req,res)=>{
    const chunks=[];
    for await(const chunk of req)chunks.push(chunk);
    received={path:req.url,method:req.method,body:Buffer.concat(chunks),headers:req.headers};
    res.writeHead(202,{"Content-Type":"application/json"});
    res.end(JSON.stringify({detail}));
  }));
  const port=await start(t,createWebhookRelay({upstreamPort}));
  const body=Buffer.from('{  "title":"café", "number":1 }\n');
  const root="http://127.0.0.1:"+port;
  const result=await fetch(root+PATH,{method:"POST",body,headers:{...headers,Cookie:"private-cookie",Authorization:"Bearer private", "X-Forwarded-Host":"invalid.test"}});
  assert.equal(result.status,202);
  assert.deepEqual(await result.json(),{detail:"Delivery received."});
  assert.equal(received.path,PATH);assert.equal(received.method,"POST");
  assert.deepEqual(received.body,body);
  assert.equal(received.headers["x-hub-signature-256"],headers["X-Hub-Signature-256"]);
  assert.equal(received.headers.cookie,undefined);
  assert.equal(received.headers.authorization,undefined);
  assert.equal(received.headers["x-forwarded-host"],undefined);
  detail="not ProjectX";
  assert.equal((await fetch(root+PATH,{method:"POST",headers,body})).status,503);
});

test("relay rejects declared and streamed oversized bodies before forwarding",async t=>{
  let calls=0;
  const port=await start(t,createWebhookRelay({send:async()=>{calls++;throw Error("unexpected")}}));
  const body=Buffer.alloc(256*1024+1,97);
  assert.equal((await fetch("http://127.0.0.1:"+port+PATH,{method:"POST",headers,body})).status,413);
  const status=await new Promise((resolve,reject)=>{
    const req=request({hostname:"127.0.0.1",port,path:PATH,method:"POST",headers:{...headers,"Transfer-Encoding":"chunked"}},res=>{res.resume();resolve(res.statusCode)});
    req.on("error",reject);req.end(body);
  });
  assert.equal(status,413);
  assert.equal(calls,0);
});
