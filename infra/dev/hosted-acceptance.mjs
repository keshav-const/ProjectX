// Owner-only hosted Phase 3 acceptance. Never starts an execution worker.
import { spawn } from "node:child_process";
import { pathToFileURL } from "node:url";

const STATE_ROOT = "/var/lib/projectx/phase3";
const INTERNAL_URL = "http://127.0.0.1:8001";
const invalid = name => { throw new Error("Invalid or missing setting: "+name); };
const required = (env, name) => {
  const value = env[name];
  if (typeof value !== "string" || !value.trim()) invalid(name);
  return value;
};

export function hostedEnvironments(env) {
  let origin;
  try {
    const url=new URL(required(env,"AUTH_URL"));
    if(url.protocol!=="https:" || url.username || url.password || url.pathname!=="/" || url.search || url.hash) invalid("AUTH_URL");
    origin=url.origin;
  } catch { invalid("AUTH_URL"); }
  const id=required(env,"PROJECTX_ACCEPTANCE_OWNER_GITHUB_ID");
  if(!/^[1-9][0-9]*$/.test(id) || !Number.isSafeInteger(Number(id))) invalid("PROJECTX_ACCEPTANCE_OWNER_GITHUB_ID");
  const port=Number(env.PORT??"10000");
  if(!Number.isInteger(port)||port<1024||port>65535||port===8001) invalid("PORT");
  const auth=required(env,"AUTH_SECRET"), service=required(env,"PROJECTX_SERVICE_SECRET"), webhook=required(env,"PROJECTX_GITHUB_WEBHOOK_SECRET");
  for(const [name,value] of [["AUTH_SECRET",auth],["PROJECTX_SERVICE_SECRET",service],["PROJECTX_GITHUB_WEBHOOK_SECRET",webhook]])
    if(Buffer.byteLength(value)<32) invalid(name);
  if(new Set([auth,service,webhook]).size!==3) invalid("distinct signing secrets");
  const backend=env.PROJECTX_PERSISTENCE ?? "legacy";
  if(!["legacy","postgres"].includes(backend)) invalid("PROJECTX_PERSISTENCE");
  const postgres=backend==="postgres";
  const webDB={}, intakeDB={};
  if(postgres){
    if(env.MONGO_URI || env.MONGODB_URI) invalid("mixed database profiles");
    const validate=(name)=>{
      const value=required(env,name);
      try {
        const url=new URL(value);
        if(!["postgresql:","postgres:"].includes(url.protocol) || !url.username || !url.password ||
           !/^[a-z0-9.-]+$/i.test(url.hostname) || !/^\/[a-z0-9_-]+$/i.test(url.pathname) ||
           url.hash || url.search!=="?sslmode=verify-full") invalid(name);
        decodeURIComponent(url.username);
        decodeURIComponent(url.password);
        return url;
      } catch { invalid(name); }
    };
    const login=validate("PROJECTX_IDENTITY_DATABASE_URL");
    const intake=validate("PROJECTX_INTAKE_DATABASE_URL");
    if(login.host!==intake.host || login.pathname!==intake.pathname ||
       decodeURIComponent(login.username)===decodeURIComponent(intake.username) ||
       decodeURIComponent(login.password)===decodeURIComponent(intake.password)) invalid("distinct SQL logins on same database");
    webDB.PROJECTX_IDENTITY_DATABASE_URL=login.href;
    intakeDB.PROJECTX_INTAKE_DATABASE_URL=intake.href;
    if(login.hostname.toLowerCase().endsWith(".pooler.supabase.com")){
      if(login.port!=="5432" || !/^px_web\.[a-z0-9]+$/.test(login.username) ||
         intake.username!=="px_intake."+login.username.split(".")[1])
        invalid("Supabase session pooler service accounts");
      intakeDB.PGSSLROOTCERT="/app/database/supabase-root-2021.crt";
    } else intakeDB.PGSSLROOTCERT="/etc/ssl/certs/ca-certificates.crt";
  } else {
    if(env.PROJECTX_IDENTITY_DATABASE_URL || env.PROJECTX_INTAKE_DATABASE_URL) invalid("PROJECTX_PERSISTENCE");
    const mongo=required(env,"MONGO_URI");
    try{
      const url=new URL(mongo);
      if(url.protocol!=="mongodb+srv:" || !url.username || !url.password || url.pathname!=="/projectx_phase3_dev" || url.hash ||
        [...url.searchParams].some(([k,v])=>/^(tls|ssl)$/i.test(k)&&v.toLowerCase()==="false" ||
          /^(tlsAllowInvalidCertificates|tlsAllowInvalidHostnames|tlsInsecure)$/i.test(k)&&v.toLowerCase()==="true"))
        invalid("MONGO_URI");
    }catch{invalid("MONGO_URI");}
    webDB.MONGO_URI=mongo;
  }
  const ownerPattern=postgres ? /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/ : /^[a-f0-9]{24}$/;
  let grants;
  try {
    grants=JSON.parse(env.PROJECTX_GITHUB_GRANTS??"[]");
    if(!Array.isArray(grants)||grants.length>1) invalid("PROJECTX_GITHUB_GRANTS");
    for(const grant of grants) {
      if(!grant || Object.keys(grant).length!==4 || grant.installation_id!==199373975 ||
         grant.repository_id!==1261334991 || grant.repository!=="keshav-const/ProjectX" ||
         typeof grant.owner!=="string" || !ownerPattern.test(grant.owner))
        invalid("PROJECTX_GITHUB_GRANTS");
    }
  } catch { invalid("PROJECTX_GITHUB_GRANTS"); }
  const common={PATH:env.PATH??"/usr/local/bin:/usr/bin:/bin",HOME:"/home/projectx",LANG:"C.UTF-8"};
  return {
    port,
    web: {...common,NODE_ENV:"production",NEXT_TELEMETRY_DISABLED:"1",HOSTNAME:"0.0.0.0",PORT:String(port),
      AUTH_URL:origin,AUTH_TRUST_HOST:"true",AUTH_SECRET:auth,
      AUTH_GITHUB_ID:required(env,"AUTH_GITHUB_ID"),AUTH_GITHUB_SECRET:required(env,"AUTH_GITHUB_SECRET"),
      ...webDB,PROJECTX_PERSISTENCE:backend,PROJECTX_HOSTED_ACCEPTANCE:"1",PROJECTX_ACCEPTANCE_OWNER_GITHUB_ID:id,
      PROJECTX_WEB_ORIGIN:origin,PROJECTX_SERVICE_URL:INTERNAL_URL,PROJECTX_SERVICE_SECRET:service,
      PROJECTX_GITHUB_WEBHOOK_SECRET:webhook},
    intake: {...common,...intakeDB,PROJECTX_PERSISTENCE:backend,PYTHONUNBUFFERED:"1",PROJECTX_INTAKE_ONLY:"1",PROJECTX_SERVICE_ROOT:postgres ? STATE_ROOT+"/postgres" : STATE_ROOT,
      PROJECTX_SERVICE_SECRET:service,PROJECTX_GITHUB_WEBHOOK_SECRET:webhook,PROJECTX_GITHUB_GRANTS:JSON.stringify(grants)},
  };
}

function run() {
  const config=hostedEnvironments(process.env);
  const children=[];
  let stopping=false;
  function stop(code) {
    if(stopping)return;
    stopping=true;
    const alive=children.filter(child=>child.exitCode===null && child.signalCode===null);
    for(const child of alive) child.kill("SIGTERM");
    if(!alive.length){process.exitCode=code;return;}
    const timer=setTimeout(()=>{
      for(const child of alive) if(child.exitCode===null&&child.signalCode===null) child.kill("SIGKILL");
    },5000);
    let remaining=alive.length;
    for(const child of alive)child.once("exit",()=>{if(--remaining===0){clearTimeout(timer);process.exitCode=code;}});
  }
  const start=(label,command,args,env)=>{
    const child=spawn(command,args,{cwd:"/app",env,stdio:["ignore","pipe","pipe"]});
    children.push(child);
    // Provider callback and connection diagnostics may contain sensitive values.
    // Keep platform stdout limited to fixed process lifecycle messages.
    child.stdout.resume();child.stderr.resume();
    child.once("error",()=>{console.error(label+" process failed to start");stop(1);});
    child.once("exit",(code,signal)=>{
      if(!stopping){console.error(label+" process exited ("+(signal??code)+")");stop(1);}
    });
  };
  process.on("SIGTERM",()=>stop(0));process.on("SIGINT",()=>stop(0));
  start("private intake","python",["-m","uvicorn","investigation_service.api:app_from_env","--factory","--host","127.0.0.1","--port","8001","--no-access-log"],config.intake);
  start("Next.js web",process.execPath,["/app/server.js"],config.web);
  console.log("Hosted acceptance starting: HTTPS platform ingress, private intake, execution disabled.");
}
if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href) {
  try {run();} catch(error) {console.error("Hosted acceptance configuration rejected:",error.message);process.exitCode=1;}
}
