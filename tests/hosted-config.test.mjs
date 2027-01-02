import test from "node:test";
import assert from "node:assert/strict";
import { hostedEnvironments } from "../infra/dev/hosted-acceptance.mjs";
const valid={
  AUTH_URL:"https://projectx-dev.example.test",
  AUTH_SECRET:"a".repeat(40),PROJECTX_SERVICE_SECRET:"b".repeat(40),PROJECTX_GITHUB_WEBHOOK_SECRET:"c".repeat(40),
  AUTH_GITHUB_ID:"synthetic-client",AUTH_GITHUB_SECRET:"synthetic-secret",
  MONGO_URI:"mongodb+srv://fake:fake@example.test/projectx_phase3_dev?retryWrites=true",
  PROJECTX_ACCEPTANCE_OWNER_GITHUB_ID:"101",PROJECTX_GITHUB_GRANTS:"[]",
  PORT:"10000",OPENAI_API_KEY:"not-forwarded",PROJECTX_GITHUB_APP_PEM:"not-forwarded",
};
test("hosted supervisor forces read-only mode and segregates secrets",()=>{
  const config=hostedEnvironments(valid);
  assert.equal(config.web.PROJECTX_HOSTED_ACCEPTANCE,"1");
  assert.equal(config.web.PROJECTX_SERVICE_URL,"http://127.0.0.1:8001");
  assert.equal(config.intake.PROJECTX_INTAKE_ONLY,"1");
  assert.equal(config.intake.PROJECTX_GITHUB_GRANTS,"[]");
  assert.equal(config.intake.PROJECTX_SERVICE_SECRET,config.web.PROJECTX_SERVICE_SECRET);
  for(const name of ["AUTH_SECRET","AUTH_GITHUB_ID","AUTH_GITHUB_SECRET","MONGO_URI","OPENAI_API_KEY","PROJECTX_GITHUB_APP_PEM"])
    assert.equal(config.intake[name],undefined);
  for(const name of ["OPENAI_API_KEY","PROJECTX_GITHUB_APP_PEM","PROJECTX_GITHUB_GRANTS"])
    assert.equal(config.web[name],undefined);
});
test("hosted configuration fails closed without secrets, exact URL or dedicated Atlas DB",()=>{
  for(const patch of [
    {AUTH_URL:"http://localhost:3000"},{AUTH_URL:"https://example.test/path"},{AUTH_SECRET:"x"},
    {PROJECTX_SERVICE_SECRET:valid.AUTH_SECRET},{PROJECTX_ACCEPTANCE_OWNER_GITHUB_ID:"bad"},
    {MONGO_URI:"mongodb+srv://user:pass@example.test/production"},{MONGO_URI:valid.MONGO_URI+"&tlsAllowInvalidCertificates=true"},
    {PROJECTX_GITHUB_GRANTS:'[{"owner":"bad"}]'},{PORT:"8001"},{AUTH_GITHUB_SECRET:""},
  ])assert.throws(()=>hostedEnvironments({...valid,...patch}),/Invalid or missing setting/);
});
test("hosted grant accepts only the approved repo/install and a Mongo owner ID",()=>{
  const grant={installation_id:199373975,repository_id:1261334991,repository:"keshav-const/ProjectX",owner:"a".repeat(24)};
  assert.deepEqual(JSON.parse(hostedEnvironments({...valid,PROJECTX_GITHUB_GRANTS:JSON.stringify([grant])}).intake.PROJECTX_GITHUB_GRANTS),[grant]);
  assert.throws(()=>hostedEnvironments({...valid,PROJECTX_GITHUB_GRANTS:JSON.stringify([{...grant,repository:"another/repo"}])}),/PROJECTX_GITHUB_GRANTS/);
});

test("SQL acceptance separates database credentials and requires TLS and exact UUID grant",()=>{
  const grant={installation_id:199373975,repository_id:1261334991,repository:"keshav-const/ProjectX",
               owner:"aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"};
  const sql={...valid,MONGO_URI:undefined,PROJECTX_PERSISTENCE:"postgres",
    PROJECTX_IDENTITY_DATABASE_URL:"postgresql://identity:one@db.invalid/postgres?sslmode=verify-full",
    PROJECTX_INTAKE_DATABASE_URL:"postgresql://intake:two@db.invalid/postgres?sslmode=verify-full",
    PROJECTX_GITHUB_GRANTS:JSON.stringify([grant]),PROJECTX_WORKER_DATABASE_URL:"never-forward",
    PROJECTX_MIGRATION_DATABASE_URL:"never-forward"};
  const {web,intake}=hostedEnvironments(sql);
  assert.equal(web.PROJECTX_IDENTITY_DATABASE_URL,sql.PROJECTX_IDENTITY_DATABASE_URL);
  assert.equal(intake.PROJECTX_INTAKE_DATABASE_URL,sql.PROJECTX_INTAKE_DATABASE_URL);
  assert.equal(intake.PROJECTX_IDENTITY_DATABASE_URL,undefined);
  assert.equal(web.PROJECTX_INTAKE_DATABASE_URL,undefined);
  assert.equal(intake.PROJECTX_INTAKE_ONLY,"1");
  for(const child of [web,intake]){
    assert.equal(child.PROJECTX_PERSISTENCE,"postgres");
    for(const name of ["MONGO_URI","PROJECTX_WORKER_DATABASE_URL","PROJECTX_MIGRATION_DATABASE_URL"])
      assert.equal(child[name],undefined);
  }
  for(const patch of [
    {PROJECTX_PERSISTENCE:"unknown"},{MONGO_URI:valid.MONGO_URI},
    {PROJECTX_GITHUB_GRANTS:JSON.stringify([{...grant,owner:"a".repeat(24)}])},
    {PROJECTX_IDENTITY_DATABASE_URL:sql.PROJECTX_INTAKE_DATABASE_URL},
    {PROJECTX_INTAKE_DATABASE_URL:sql.PROJECTX_INTAKE_DATABASE_URL.replace("verify-full","disable")},
    {PROJECTX_IDENTITY_DATABASE_URL:sql.PROJECTX_IDENTITY_DATABASE_URL.replace("db.invalid","other.invalid")},
  ])assert.throws(()=>hostedEnvironments({...sql,...patch}),/Invalid or missing setting/);
});

test("Supabase accepts distinct service accounts on one session pooler project",()=>{
  const uri=user=>"postgresql://"+user+".example:"+user+"pass@aws-1-example.pooler.supabase.com:5432/postgres?sslmode=verify-full";
  const sql={...valid,MONGO_URI:undefined,PROJECTX_PERSISTENCE:"postgres",
    PROJECTX_IDENTITY_DATABASE_URL:uri("px_web"),PROJECTX_INTAKE_DATABASE_URL:uri("px_intake"),
    PROJECTX_DATABASE_ADMIN_URL:"never-forward"};
  const {web,intake}=hostedEnvironments(sql);
  assert.equal(intake.PGSSLROOTCERT,"/app/database/supabase-root-2021.crt");
  for(const child of [web,intake]){
    assert.equal(child.NODE_EXTRA_CA_CERTS,undefined);
    assert.equal(child.PROJECTX_DATABASE_ADMIN_URL,undefined);
  }
  assert.throws(()=>hostedEnvironments({...sql,PROJECTX_IDENTITY_DATABASE_URL:uri("postgres")}));
  assert.throws(()=>hostedEnvironments({...sql,PROJECTX_INTAKE_DATABASE_URL:uri("px_intake").replace(".example:",".other:")}));
  assert.throws(()=>hostedEnvironments({...sql,PROJECTX_IDENTITY_DATABASE_URL:uri("px_web").replace("5432","6543"),
    PROJECTX_INTAKE_DATABASE_URL:uri("px_intake").replace("5432","6543")}));
});
