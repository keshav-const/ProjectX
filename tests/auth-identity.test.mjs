import test from "node:test";
import assert from "node:assert/strict";
import { numericGithubId, githubOAuthIdentity, githubIdentityAllowed, hostedAcceptance } from "../lib/authIdentity.ts";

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
