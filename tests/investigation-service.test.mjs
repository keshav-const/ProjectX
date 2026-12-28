import test from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { signServiceIdentity, serviceOrigin, serviceRoute } from "../lib/investigationService.ts";

test("server assertion interoperates with Python verifier",()=>{
  const secret="x".repeat(32), token=signServiceIdentity("user_123",secret,100);
  const result=spawnSync("python",["-c","from investigation_service.auth import verify; import sys; print(verify(sys.argv[1].encode(),sys.argv[2],101))",secret,token],{encoding:"utf8"});
  assert.equal(result.status,0,result.stderr);
  assert.equal(result.stdout.trim(),"user_123");
  assert.throws(()=>signServiceIdentity("invalid owner",secret));
});

test("BFF only maps fixed operations; no arbitrary path or destination",()=>{
  const id="a".repeat(32);
  assert.equal(serviceRoute([],"POST",new URLSearchParams()),"/v1/jobs");
  assert.equal(serviceRoute([id,"stream"],"GET",new URLSearchParams("after=2")),"/v1/jobs/"+id+"/stream?after=2");
  assert.equal(serviceRoute(["github","delivery","context"],"GET",new URLSearchParams("q=total")),"/v1/github/inbox/delivery/context?q=total&role=head");
  for (const parts of [[".."],[id,"unknown"],["github","webhook"],[id,"artifact","extra"]]) assert.equal(serviceRoute(parts,"GET",new URLSearchParams()),null);
  assert.equal(serviceRoute([id,"cancel"],"GET",new URLSearchParams()),null);
  assert.equal(serviceOrigin("http://127.0.0.1:8001"),"http://127.0.0.1:8001");
  for (const url of ["http://example.com","https://user:pass@example.com","https://example.com/other","file:///tmp"]) assert.throws(()=>serviceOrigin(url));
});
