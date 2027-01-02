import test from "node:test";
import assert from "node:assert/strict";
import { Pool } from "pg";
import { createPostgresIdentityStore, identityConfig } from "../lib/postgresIdentityStore.ts";

const profile = { login:"demo", name:null, email:null, avatarUrl:null };
test("identity connection fails closed and never prints supplied secrets", () => {
  for (const input of ["", "postgres://user:secret@remote/db?sslmode=disable",
    "postgres://user:secret@remote/db?sslmode=verify-full&host=localhost",
    "postgres://user:secret@remote/db?sslmode=require"])
    assert.throws(() => identityConfig(input), {message:"Invalid PostgreSQL identity configuration"});
  assert.equal(identityConfig("postgres://user@remote/db?sslmode=verify-full").ssl.rejectUnauthorized,true);
});
test("identity rejects invalid claims and propagates database failure", async () => {
  const store = createPostgresIdentityStore(() => { throw Error("unavailable"); });
  assert.equal(await store.verify("a".repeat(24),1),false);
  await assert.rejects(store.resolve(0,profile),/Invalid provider/);
  await assert.rejects(store.resolve(1,profile),/unavailable/);
});
const url = process.env.PROJECTX_TEST_DATABASE_URL;
test("concurrent first logins share one persisted UUID", {skip:!url}, async () => {
  const cfg=identityConfig(url);
  assert.equal(cfg.host,"127.0.0.1");
  assert.equal(cfg.database,"projectx_test");
  const pool=new Pool(cfg);
  try {
    const store=createPostgresIdentityStore(()=>pool);
    const owners=await Promise.all(Array.from({length:12},()=>store.resolve(8675309,profile)));
    assert.equal(new Set(owners).size,1);
    assert.equal(await store.resolve(8675309,{...profile,login:"renamed"}),owners[0]);
    const other=await store.resolve(8675310,profile);
    assert.equal(await store.verify(owners[0],8675309),true);
    assert.equal(await store.verify(other,8675309),false);
    assert.equal(await store.verify(owners[0],8675310),false);
  } finally { await pool.end(); }
});

test("only pooler database sockets receive the public Supabase root",()=>{
  const url="postgresql://px_web.example:fake@db.pooler.supabase.com:5432/postgres?sslmode=verify-full";
  const tls=identityConfig(url).ssl;
  assert.equal(tls.rejectUnauthorized,true);
  assert.match(tls.ca,/BEGIN CERTIFICATE/);
  assert.equal(identityConfig(url.replace(".com:",".com.invalid:")).ssl.ca,undefined);
});
