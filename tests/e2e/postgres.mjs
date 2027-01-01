// Disposable loopback database only. Seed encrypted Auth.js cookies outside Next.
import assert from "node:assert/strict";
import { createHmac, randomBytes } from "node:crypto";
import { spawn } from "node:child_process";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { encode } from "next-auth/jwt";
import { Pool } from "pg";
import { identityConfig, createPostgresIdentityStore } from "../../lib/postgresIdentityStore.ts";

const dsn=process.env.PROJECTX_TEST_DATABASE_URL;
const config=identityConfig(dsn);
assert.equal(config.host,"127.0.0.1");
assert.equal(config.database,"projectx_test");
const admin=new Pool(config);
const password=()=>randomBytes(32).toString("hex");
const root=await mkdtemp(join(tmpdir(),"px-sql-"));
const children=[];
const port=()=>new Promise((resolve,reject)=>{
  const server=createServer();
  server.on("error",reject);
  server.listen(0,"127.0.0.1",()=>{
    const number=server.address().port;
    server.close(()=>resolve(number));
  });
});
const [internal,external]=await Promise.all([port(),port()]);
const web="http://127.0.0.1:"+external;
const api="http://127.0.0.1:"+internal;
const auth=password(), webhook=password(), service=password();
const common={PATH:process.env.PATH,HOME:process.env.HOME,LANG:"C.UTF-8",
  PROJECTX_SERVICE_SECRET:service,PROJECTX_GITHUB_WEBHOOK_SECRET:webhook,PROJECTX_PERSISTENCE:"postgres"};
function start(command,args,env){
  const child=spawn(command,args,{env:{...common,...env},stdio:"ignore"});
  children.push(child);
}
async function ready(url){
  for(let n=0;n<120;n++){
    try { if((await fetch(url,{signal:AbortSignal.timeout(2000)})).ok)return; } catch {}
    if(children.some(c=>c.exitCode!==null)) throw Error("Service exited during startup");
    await sleep(250);
  }
  throw Error("Readiness timeout");
}
let identities;
try {
  await admin.query(await readFile("database/runtime_roles.sql","utf8"));
  const uri={};
  for(const name of ["identity","intake"]){
    const url=new URL(dsn);
    url.username="test_"+name;
    url.password=password();
    await admin.query("CREATE ROLE test_"+name+" LOGIN PASSWORD '"+url.password+"' IN ROLE projectx_"+name);
    uri[name]=url.href;
  }
  identities=new Pool(identityConfig(uri.identity));
  const store=createPostgresIdentityStore(()=>identities);
  const owner=await store.resolve(711001,{login:"demo",email:null,name:null,avatarUrl:null});
  assert.equal(await store.verify(owner,711001),true);
  await admin.query("INSERT INTO projectx.repositories VALUES (777001,'fixture/payments')");
  await admin.query("INSERT INTO projectx.installation_grants VALUES (777002,777001,$1)",[owner]);
  start(process.env.PROJECTX_TEST_PYTHON??"python",["-m","uvicorn","investigation_service.api:app_from_env",
    "--factory","--host","127.0.0.1","--port",String(internal)],{
    PROJECTX_SERVICE_ROOT:root,PROJECTX_INTAKE_ONLY:"1",PROJECTX_INTAKE_DATABASE_URL:uri.intake,
    PROJECTX_GITHUB_GRANTS:JSON.stringify([{installation_id:777002,repository_id:777001,repository:"fixture/payments",owner}])});
  await ready(api+"/health");
  start(process.execPath,["node_modules/next/dist/bin/next","start","--hostname","127.0.0.1","--port",String(external)],{
    AUTH_URL:web,AUTH_SECRET:auth,AUTH_TRUST_HOST:"true",AUTH_GITHUB_ID:"synthetic",AUTH_GITHUB_SECRET:password(),
    NODE_ENV:"production",NEXT_TELEMETRY_DISABLED:"1",PROJECTX_HOSTED_ACCEPTANCE:"1",
    PROJECTX_ACCEPTANCE_OWNER_GITHUB_ID:"711001",PROJECTX_IDENTITY_DATABASE_URL:uri.identity,
    PROJECTX_WEB_ORIGIN:web,PROJECTX_SERVICE_URL:api});
  await ready(web+"/investigations");
  const salt="authjs.session-token";
  async function headers(backend){
    const cookie=await encode({secret:auth,salt,maxAge:300,token:{
      sub:owner,userId:owner,githubId:711001,identityBackend:backend,name:"demo"}});
    return {Cookie:salt+"="+cookie};
  }
  const user=await headers("postgres");
  const proof=web+"/api/acceptance/identity";
  assert.equal((await fetch(proof,{headers:await headers("legacy")})).status,401);
  assert.deepEqual(await (await fetch(proof,{headers:user})).json(),
    {persisted:true,uniqueGithubIdentity:true,ownerId:owner});
  const jobs=web+"/api/investigation-jobs";
  assert.equal((await fetch(jobs,{headers:user,method:"POST"})).status,403);
  const body=JSON.stringify({action:"opened",installation:{id:777002},
    repository:{id:777001,full_name:"fixture/payments"},issue:{number:4,title:"Synthetic event"}});
  const signature="sha256="+createHmac("sha256",webhook).update(body).digest("hex");
  for(const delivery of ["sql-delivery","sql-redelivery"]){
    const res=await fetch(web+"/api/github/webhook",{method:"POST",body,headers:{
      "Content-Type":"application/json","X-GitHub-Event":"issues","X-GitHub-Delivery":delivery,
      "X-Hub-Signature-256":signature}});
    assert.equal(res.status,202);
  }
  const inbox=await (await fetch(jobs+"/github",{headers:user})).json();
  assert.equal(inbox.length,1);
  assert.equal(inbox[0].title,"Synthetic event");
  console.log("SQL production HTTP smoke passed with restricted logins, seeded Auth.js session and signed test delivery");
} finally {
  for(const child of children.reverse()){
    if(child.exitCode===null){
      child.kill("SIGTERM");
      await Promise.race([new Promise(resolve=>child.once("exit",resolve)),sleep(3000)]);
      if(child.exitCode===null) child.kill("SIGKILL");
    }
  }
  await identities?.end();
  await admin.end();
  await rm(root,{recursive:true,force:true});
}
