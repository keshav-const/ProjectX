import test from "node:test";
import assert from "node:assert/strict";
import { createHmac } from "node:crypto";
import { forwardGithubWebhook } from "../lib/investigationService.ts";

const config={service:"http://127.0.0.1:8001",secret:"webhook-test-secret".repeat(3)};
const payload=Buffer.from('{ "action": "opened", "title": "नमस्ते" }\n');
function request(body=payload, overrides={}) {
  return new Request("https://example.test/api/github/webhook",{
    method:"POST",body,headers:{
      "Content-Type":"application/json",
      "X-Hub-Signature-256":"sha256="+createHmac("sha256",config.secret).update(body).digest("hex"),
      "X-GitHub-Event":"issues","X-GitHub-Delivery":"delivery-1","Cookie":"never-forward","Authorization":"Bearer never-forward",
      ...overrides,
    },
  });
}

test("webhook ingress forwards exact signed bytes and only fixed headers",async()=>{
  const result=await forwardGithubWebhook(request(),config,async(url,init)=>{
    assert.equal(url,"http://127.0.0.1:8001/v1/github/webhook");
    assert.deepEqual(Buffer.from(init.body),payload);
    assert.deepEqual(Object.keys(init.headers).sort(),["Content-Type","X-GitHub-Delivery","X-GitHub-Event","X-Hub-Signature-256"].sort());
    assert.equal(init.redirect,"error");
    return Response.json({sensitive:"internal"}, {status:202});
  });
  assert.equal(result.status,202);
  assert.deepEqual(await result.json(),{detail:"Delivery received."});
});

test("webhook ingress refuses tampering, malformed headers, non-JSON, oversized and invalid destination",async()=>{
  let forwarded=0;
  const send=async()=>{forwarded++;return new Response(null,{status:202});};
  assert.equal((await forwardGithubWebhook(request(payload,{"X-Hub-Signature-256":"sha256="+"a".repeat(64)}),config,send)).status,403);
  assert.equal((await forwardGithubWebhook(request(payload,{"X-GitHub-Delivery":"../bad"}),config,send)).status,400);
  assert.equal((await forwardGithubWebhook(request(payload,{"Content-Type":"text/plain"}),config,send)).status,415);
  assert.equal((await forwardGithubWebhook(request(Buffer.alloc(256*1024+1)),config,send)).status,413);
  assert.equal((await forwardGithubWebhook(request(),{...config,service:"http://example.com"},send)).status,503);
  assert.equal((await forwardGithubWebhook(request(),{},send)).status,503);
  assert.equal(forwarded,0);
});

test("failed upstream never returns an internal error body",async()=>{
  const result=await forwardGithubWebhook(request(),config,async()=>Response.json({secret:"no"},{status:422}));
  assert.equal(result.status,422);assert.deepEqual(await result.json(),{detail:"Delivery refused."});
});
