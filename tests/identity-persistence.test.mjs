import test from "node:test";
import assert from "node:assert/strict";
import { createMongoIdentityStore } from "../lib/mongoIdentityStore.ts";

const owner = "0123456789abcdef01234567";
const githubId = 123;
const profile = { email: null, login: "test-user", name: null, avatarUrl: null };

function setup(overrides = {}) {
  const calls = [];
  const store = createMongoIdentityStore({
    async initialize() { calls.push("initialize"); },
    async update(id, data, upsert) {
      calls.push(["update", id, data, upsert]);
      return owner;
    },
    async inspect(id, providerId) {
      calls.push(["inspect", id, providerId]);
      return { matched: true, count: 1, uniqueIndex: true };
    },
    ...overrides,
  });
  return { store, calls };
}

test("identity resolution initializes unique index before upsert and returns persisted ID", async () => {
  const { store, calls } = setup();
  assert.equal(await store.resolve(githubId, profile), owner);
  assert.deepEqual(calls, ["initialize", ["update", githubId, profile, true]]);
});

test("concurrent first-login unique conflict resolves winning row with no second insert", async () => {
  const attempts = [];
  const { store } = setup({
    async update(id, data, upsert) {
      assert.equal(id, githubId);
      assert.deepEqual(data, profile);
      attempts.push(upsert);
      if (upsert) throw Object.assign(new Error("duplicate"), { code: 11000 });
      return owner;
    },
  });
  assert.equal(await store.resolve(githubId, profile), owner);
  assert.deepEqual(attempts, [true, false]);
});

test("unavailable database or missing row cannot produce an application identity", async () => {
  const dbError = new Error("database unavailable");
  const unavailable = setup({ async initialize() { throw dbError; } });
  await assert.rejects(unavailable.store.resolve(githubId, profile), e => e === dbError);
  assert.deepEqual(unavailable.calls, []);
  let updates = 0;
  const { store } = setup({ async update() { updates++; throw dbError; } });
  await assert.rejects(store.resolve(githubId, profile), e => e === dbError);
  assert.equal(updates, 1);
  for (const result of [null, "", "malformed"]) {
    const missing = setup({ async update() { return result; } });
    await assert.rejects(missing.store.resolve(githubId, profile), /Missing persisted identity/);
  }
  const conflicting = setup({
    async update(_id, _profile, upsert) {
      if (upsert) throw Object.assign(new Error("duplicate"), { code: 11000 });
      return null;
    },
  });
  await assert.rejects(conflicting.store.resolve(githubId, profile), /Missing persisted identity/);
});

test("verification checks the exact owner/provider pair and all three proof conditions", async () => {
  const { store, calls } = setup();
  assert.equal(await store.verify(owner, githubId), true);
  assert.deepEqual(calls, [["inspect", owner, githubId]]);
  assert.equal(await store.verify("not-an-id", githubId), false);
  assert.equal(calls.length, 1);
  for (const bad of [{ matched: false }, { count: 0 }, { count: 2 }, { uniqueIndex: false }]) {
    const unverified = setup({ async inspect() {
      return { matched: true, count: 1, uniqueIndex: true, ...bad };
    } });
    assert.equal(await unverified.store.verify(owner, githubId), false);
  }
  const unavailable = setup({ async inspect() { throw new Error("offline"); } });
  await assert.rejects(unavailable.store.verify(owner, githubId), /offline/);
});
