import test from "node:test";
import assert from "node:assert/strict";
import { numericGithubId, githubOAuthIdentity, githubIdentityAllowed, hostedAcceptance, githubScopeAllowed } from "../lib/authIdentity.ts";

test("OAuth identities require matching positive safe-integer account and profile IDs",()=>{
  assert.equal(githubOAuthIdentity("123",123),123);
  assert.equal(githubOAuthIdentity("123",124),null);
  for(const value of [undefined,null,"", "12x", "1e2", "1.5", -2, 0, true, Number.MAX_SAFE_INTEGER+1])
    assert.equal(numericGithubId(value),null);
  assert.equal(githubOAuthIdentity("123",undefined),null);
});
test("hosted acceptance restricts immutable owner identity and fails closed without it",()=>{
  assert.equal(hostedAcceptance({}),false);
  assert.equal(githubIdentityAllowed(123,{}),true);
  assert.equal(githubIdentityAllowed(123,{PROJECTX_HOSTED_ACCEPTANCE:"1"}),false);
  const env={PROJECTX_HOSTED_ACCEPTANCE:"1",PROJECTX_ACCEPTANCE_OWNER_GITHUB_ID:"123"};
  assert.equal(githubIdentityAllowed(123,env),true);
  assert.equal(githubIdentityAllowed(456,env),false);
  assert.equal(githubIdentityAllowed(undefined,env),false);
});

test("hosted acceptance never authorizes OAuth repository scopes",()=>{
  const env={PROJECTX_HOSTED_ACCEPTANCE:"1"};
  assert.equal(githubScopeAllowed("read:user,user:email",env),true);
  assert.equal(githubScopeAllowed("read:user public_repo",env),false);
  assert.equal(githubScopeAllowed("repo",env),false);
  assert.equal(githubScopeAllowed(undefined,env),false);
  assert.equal(githubScopeAllowed("repo",{}),true);
});
