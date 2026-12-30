/**
 * Disposable production-build integration test. No live GitHub/OAuth credentials
 * or production data. Seed real Auth.js encrypted cookies for two synthetic
 * identities; exercise the genuine session decoder, BFF, API, worker, SSE,
 * browser UI and webhook ingress. This does not exercise OAuth callbacks.
 */
import assert from "node:assert/strict";
import { createHash, createHmac, randomBytes } from "node:crypto";
import { spawn, spawnSync } from "node:child_process";
import { mkdtemp, chmod, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { createServer } from "node:net";
import { join } from "node:path";
import { encode } from "next-auth/jwt";

const root=await mkdtemp(join(tmpdir(),"projectx-phase3-e2e-"));
await chmod(root,0o700);
const processes=[];
const cookieName="authjs.session-token";
const secret=randomBytes(48).toString("hex");
const serviceSecret=randomBytes(48).toString("hex");
const webhookSecret=randomBytes(48).toString("hex");
const owner="phase3-alice",other="phase3-bob";
const sentinel="synthetic-provider-token-never-in-session-json";
const grant={installation_id:12,repository_id:34,repository:"fixture/payments",owner};
const python=process.env.PROJECTX_TEST_PYTHON ?? "python";
const httpOnly=process.argv.includes("--http-only");
let browser;

function port(){
  return new Promise((resolve,reject)=>{
    const server=createServer();server.once("error",reject);
    server.listen(0,"127.0.0.1",()=>{const value=server.address().port;server.close(err=>err?reject(err):resolve(value));});
  });
}
const [apiPort,webPort]=await Promise.all([port(),port()]);
assert.notEqual(apiPort,webPort);
const api="http://127.0.0.1:"+apiPort;
const web="http://127.0.0.1:"+webPort;
const endpoint=web+"/api/investigation-jobs";
const env={
  PATH:process.env.PATH,HOME:process.env.HOME,LANG:"C.UTF-8",
  NODE_ENV:"production",NEXT_TELEMETRY_DISABLED:"1",
  AUTH_SECRET:secret,AUTH_URL:web,AUTH_TRUST_HOST:"true",
  AUTH_GITHUB_ID:"synthetic-client",AUTH_GITHUB_SECRET:"synthetic-secret",
  PROJECTX_SERVICE_ROOT:root,PROJECTX_SERVICE_URL:api,PROJECTX_SERVICE_SECRET:serviceSecret,
  PROJECTX_WEB_ORIGIN:web,PROJECTX_GITHUB_WEBHOOK_SECRET:webhookSecret,
  PROJECTX_GITHUB_GRANTS:JSON.stringify([grant]),
};
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function start(command,args,overrides={}){
  const proc=spawn(command,args,{env:{...env,...overrides},stdio:["ignore","pipe","pipe"]});
  processes.push(proc);
  // Discard output, including any incidental server diagnostics. Tests print
  // only explicit milestones, never session cookies or secret values.
  proc.stdout.resume(); proc.stderr.resume();
  proc.on("error",()=>{});
  return proc;
}
async function waitFor(check,description,timeout=30_000){
  const deadline=Date.now()+timeout; let last;
  while(Date.now()<deadline){
    try{const value=await check(); if(value)return value;}catch(e){last=e;}
    await sleep(200);
  }
  throw Error("Timed out: "+description+(last?" ("+last.name+")":""));
}
function operator(code){
  const result=spawnSync(python,["-c",code],{env,encoding:"utf8",timeout:30_000});
  assert.equal(result.status,0,"Local synthetic operator setup failed");
}
async function token(id,maxAge=600){
  return encode({secret,salt:cookieName,maxAge,token:{
    sub:id,userId:id,githubId:id===owner?101:102,githubLogin:id,
    name:id,githubAccessToken:sentinel,privateAccess:false,
  }});
}
const alice=await token(owner),bob=await token(other),expired=await token(owner,-60);
function request(path,session=alice,init={}){
  const headers=new Headers(init.headers);
  if(session)headers.set("Cookie",cookieName+"="+session);
  if(init.method==="POST")headers.set("Origin",headers.get("Origin")??web);
  return fetch(endpoint+path,{...init,headers,redirect:"manual",signal:AbortSignal.timeout(35_000)});
}
async function json(response,status){
  assert.equal(response.status,status,"Unexpected HTTP status");
  return response.json();
}
async function submit(fixture,key){
  return json(await request("",alice,{method:"POST",headers:{"Content-Type":"application/json","Idempotency-Key":key},body:JSON.stringify({fixture})}),202);
}
async function inspect(job){
  const result=await request("/"+job.id+"/stream");
  assert.equal(result.status,200);
  assert.match(result.headers.get("content-type"),/text\/event-stream/);
  const events=await result.text();
  assert.match(events,/event: transition/);assert.match(events,/event: terminal/);
  const final=await json(await request("/"+job.id),200);
  assert.equal(final.status,"completed");assert.equal(final.verdict,"reproduced");
  const artifact=await request("/"+job.id+"/artifact");
  assert.equal(artifact.status,200);
  const bytes=Buffer.from(await artifact.arrayBuffer());
  const digest=createHash("sha256").update(bytes).digest("hex");
  assert.equal(digest,final.artifact_sha256);assert.equal(artifact.headers.get("x-artifact-sha256"),digest);
  const report=JSON.parse(bytes);
  assert.equal(report.verdict,"reproduced");
  assert.equal((await request("/"+job.id+"/artifact",bob)).status,404);
  const history=await json(await request("/"+job.id+"/events"),200);
  const replay=await request("/"+job.id+"/stream",alice,{headers:{"Last-Event-ID":String(history.at(-1).sequence)}});
  assert.equal(replay.status,200);const tail=await replay.text();
  assert.match(tail,/event: terminal/);assert.doesNotMatch(tail,/event: transition/);
  return final;
}
async function webhook(payload,event,delivery,valid=true){
  const raw=JSON.stringify(payload);
  const signature="sha256="+createHmac("sha256",webhookSecret).update(raw).digest("hex");
  return fetch(web+"/api/github/webhook",{method:"POST",headers:{
    "Content-Type":"application/json","X-Hub-Signature-256":valid?signature:"sha256="+"0".repeat(64),
    "X-GitHub-Event":event,"X-GitHub-Delivery":delivery,
  },body:raw,signal:AbortSignal.timeout(10000)});
}
const pr={action:"opened",installation:{id:12},repository:{id:34,full_name:grant.repository},
  pull_request:{number:1,title:"Synthetic duplicate payment",base:{sha:"a".repeat(40),repo:{id:34}},
  head:{sha:"b".repeat(40),repo:{id:34}}}};
async function browserFlow(){
  // Playwright is an explicit CI-only test tool; no production dependency.
  const { chromium }=await import("playwright");
  browser=await chromium.launch({headless:true});
  const context=await browser.newContext();
  await context.addCookies([{name:cookieName,value:alice,url:web,httpOnly:true,sameSite:"Lax"}]);
  const page=await context.newPage();
  await page.goto(web+"/investigations");
  await page.getByRole("button",{name:"Start investigation"}).waitFor({timeout:15_000});
  await page.getByText(owner,{exact:true}).waitFor({timeout:15_000});
  for(const fixture of ["payment-python","payment-typescript"]){
    // Reload to clear any previous evidence report before checking the new one.
    await page.reload();
    await page.getByRole("button",{name:"Start investigation"}).waitFor({timeout:15_000});
    await page.getByRole("combobox",{name:"Fixture",exact:true}).selectOption(fixture);
    const submitted=page.waitForResponse(r=>r.url()===endpoint&&r.request().method()==="POST"&&r.status()===202);
    await page.getByRole("button",{name:"Start investigation"}).click();
    const job=await (await submitted).json();
    await page.getByText("Job "+job.id,{exact:true}).waitFor({timeout:10_000});
    // Start opens the actual selected job; wait for its persisted terminal state.
    await page.getByRole("button",{name:"Inspect evidence"}).waitFor({timeout:30_000});
    await page.getByRole("button",{name:"Inspect evidence"}).click();
    await page.getByRole("heading",{name:"Reproduced",exact:true}).waitFor({timeout:10_000});
    await inspect(job);
    console.log("Chromium verified fixture and evidence: "+fixture);
  }
  await page.getByRole("button",{name:"Load inbox"}).click();
  await page.getByLabel("Pull request").waitFor({timeout:10_000});
  await page.getByLabel("Pull request").selectOption("fixture-delivery");
  await page.getByLabel("Symbol search").fill("total");
  await page.getByRole("button",{name:"Search",exact:true}).click();
  await page.getByText(/billing.py:1–2 · total/).waitFor({timeout:10_000});
  // A distinct browser context must not see Alice's jobs or repository.
  const otherContext=await browser.newContext();
  await otherContext.addCookies([{name:cookieName,value:bob,url:web,httpOnly:true,sameSite:"Lax"}]);
  const otherPage=await otherContext.newPage();
  await otherPage.goto(web+"/investigations");
  await otherPage.getByText("No investigations yet.",{exact:true}).waitFor({timeout:10_000});
  const otherInbox=otherPage.waitForResponse(r=>r.url()===endpoint+"/github"&&r.status()===200);
  await otherPage.getByRole("button",{name:"Load inbox"}).click();
  assert.deepEqual(await (await otherInbox).json(),[]);
  assert.equal(await otherPage.getByLabel("Pull request").count(),0);
  assert.deepEqual(await json(await request("/github",bob),200),[]);
  await otherContext.close();
  console.log("Chromium verified owner isolation and static context UI");
  return {context,page};
}
try{
  start(python,["-m","uvicorn","investigation_service.api:app_from_env","--factory","--host","127.0.0.1","--port",String(apiPort),"--no-access-log"]);
  start(process.execPath,["node_modules/next/dist/bin/next","start","--hostname","127.0.0.1","--port",String(webPort)]);
  await waitFor(async()=> (await fetch(api+"/health")).ok,"internal API readiness");
  await waitFor(async()=> (await fetch(web+"/investigations")).ok,"Next production readiness");
  const sessionResponse=await fetch(web+"/api/auth/session",{headers:{Cookie:cookieName+"="+alice}});
  const session=await json(sessionResponse,200);
  assert.equal(session.user.id,owner);
  assert.ok(!JSON.stringify(session).includes(sentinel));
  assert.ok(!("githubAccessToken" in session));
  assert.equal((await request("",null)).status,401);
  assert.equal((await request("",expired)).status,401);
  const tampered=alice.slice(0,alice.length-20)+(alice.at(-20)==="a"?"b":"a")+alice.slice(-19);
  assert.equal((await request("",tampered)).status,401);
  assert.equal((await request("",null,{headers:{Authorization:"Bearer "+alice}})).status,401);
  assert.equal((await request("",alice,{method:"POST",headers:{Origin:"https://untrusted.example","Content-Type":"application/json","Idempotency-Key":"bad-origin"},body:'{"fixture":"payment-python"}'})).status,403);
  assert.equal((await request("",alice,{method:"POST",headers:{"Content-Type":"application/json","Idempotency-Key":"bad-specification"},body:'{"fixture":"payment-python","source":"forbidden"}'})).status,422);
  console.log("Verified Auth.js session, redaction, unauthenticated/expired/tampered and cross-origin refusal");

  const cancelled=await submit("payment-python","cancel-fixture");
  assert.equal((await json(await request("/"+cancelled.id+"/cancel",alice,{method:"POST"}),200)).status,"cancelled");
  assert.equal((await request("/"+cancelled.id+"/cancel",bob,{method:"POST"})).status,404);
  const recover=await submit("payment-python","recovery-fixture");
  operator("from investigation_service.store import Store; from investigation_service.config import configured_root; assert Store(configured_root()/'jobs.db').claim() is not None");
  start(python,["-m","investigation_service.worker"]);
  await waitFor(async()=>(await json(await request("/"+recover.id),200)).status==="failed","interrupted attempt recovery");
  const retry=await json(await request("/"+recover.id+"/retry",alice,{method:"POST"}),202);
  await inspect(retry);
  console.log("Verified cancellation, interrupted-attempt recovery, retry and SSE replay");
  assert.equal((await webhook(pr,"pull_request","bad-signature",false)).status,403);
  assert.equal((await webhook(pr,"pull_request","fixture-delivery")).status,202);
  assert.equal((await webhook(pr,"pull_request","duplicate-delivery")).status,202);
  assert.equal((await json(await request("/github"),200)).length,1);
  assert.deepEqual(await json(await request("/github",bob),200),[]);
  operator(`import hashlib
from investigation_service.config import configured_root
from investigation_service.store import Store
from investigation_service.github_intake import Inbox,configured_grants
from investigation_service.artifacts import Artifacts
from investigation_service.index_repository import IndexStore
from investigation_service.repo_index import build_index
from investigation_service.github_source import SourceSnapshot,SourceFile
root=configured_root()
source="def total():\\n    return 42\\n"
data=source.encode()
digest=hashlib.sha1(f"blob {len(data)}\\0".encode()+data).hexdigest()
index=build_index(SourceSnapshot("fixture/payments","b"*40,"c"*40,(SourceFile("billing.py",digest,source),),0))
IndexStore(Inbox(Store(root/"jobs.db"),configured_grants(),None),Artifacts(root)).publish("fixture-delivery","head",index)`);
  const contextPath="/github/fixture-delivery/context?q=total";
  const context=await json(await request(contextPath),200);
  assert.equal(context.matches[0].symbol,"total");
  assert.equal((await request(contextPath,bob)).status,404);
  let browserState;
  if(httpOnly){
    for(const fixture of ["payment-python","payment-typescript"]){
      await inspect(await submit(fixture,"http-"+fixture));
      console.log("HTTP verified fixture and evidence: "+fixture);
    }
  }else browserState=await browserFlow();
  assert.equal((await webhook({action:"suspend",installation:{id:12}},"installation","suspend")).status,202);
  assert.deepEqual(await json(await request("/github"),200),[]);
  assert.equal((await request(contextPath)).status,404);
  assert.equal((await webhook(pr,"pull_request","after-revoke")).status,403);
  if(browserState){
    const {page,context}=browserState;
    const refreshed=page.waitForResponse(r=>r.url()===endpoint+"/github"&&r.status()===200);
    await page.getByRole("button",{name:"Load inbox"}).click();
    assert.deepEqual(await (await refreshed).json(),[]);
    await page.getByText(/billing.py:1–2 · total/).waitFor({state:"hidden",timeout:10_000});
    await context.close();
    console.log("Chromium cleared previously displayed repository context after revocation refresh");
  }
  assert.deepEqual(await json(await request("",bob),200),[]);
  console.log("Verified signed public ingress, deduplication, index authorization and durable revocation");
  // Explicit hosted mode permits only the approved provider account and read
  // operations, even with genuine encrypted test cookies. No live DB is used.
  assert.equal((await fetch(web+"/api/acceptance/identity",{headers:{Cookie:cookieName+"="+alice}})).status,404);
  const hostedPort=await port(),hosted="http://127.0.0.1:"+hostedPort;
  start(process.execPath,["node_modules/next/dist/bin/next","start","--hostname","127.0.0.1","--port",String(hostedPort)],{
    AUTH_URL:hosted,PROJECTX_WEB_ORIGIN:hosted,
    PROJECTX_HOSTED_ACCEPTANCE:"1",PROJECTX_ACCEPTANCE_OWNER_GITHUB_ID:"101",
  });
  await waitFor(async()=> (await fetch(hosted+"/investigations")).ok,"hosted acceptance readiness");
  const hostedHeaders={Cookie:cookieName+"="+alice,Origin:hosted,"Content-Type":"application/json","Idempotency-Key":"hosted-disabled"};
  const hostedJobs=hosted+"/api/investigation-jobs";
  assert.equal((await fetch(hostedJobs,{headers:hostedHeaders})).status,200);
  assert.equal((await fetch(hostedJobs,{headers:{Cookie:cookieName+"="+bob}})).status,401);
  assert.equal((await fetch(hostedJobs,{method:"POST",headers:hostedHeaders,body:'{"fixture":"payment-python"}'})).status,403);
  for(const path of ["/api/analyze","/api/analyze-diff"]){
    assert.equal((await fetch(hosted+path,{method:"POST",headers:hostedHeaders,body:"{}"})).status,403);
  }
  assert.equal((await fetch(hosted+"/api/acceptance/identity",{headers:hostedHeaders})).status,401);
  console.log("Verified hosted owner-only, read-only acceptance boundary; synthetic identity is not MongoDB proof");
  console.log("Phase 3 "+(httpOnly?"authenticated HTTP":"authenticated Chromium")+" integration PASSED (synthetic sessions; no real OAuth exchange)");
}finally{
  if(browser) await browser.close();
  for(const proc of processes.reverse()){
    if(proc.exitCode===null&&proc.signalCode===null){
      proc.kill("SIGTERM");
      await Promise.race([new Promise(r=>proc.once("exit",r)),sleep(3000)]);
      if(proc.exitCode===null&&proc.signalCode===null)proc.kill("SIGKILL");
    }
  }
  await rm(root,{recursive:true,force:true});
}
