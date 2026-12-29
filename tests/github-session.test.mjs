import test from "node:test";
import assert from "node:assert/strict";
import { encode } from "next-auth/jwt";
import { githubAccessToken } from "../lib/githubSession.ts";

test("GitHub token remains bound to the encrypted Auth.js cookie and user", async () => {
  const before = { ...process.env };
  const secret = "synthetic-test-only-secret".repeat(3);
  try {
    process.env.AUTH_SECRET = secret;
    delete process.env.AUTH_URL;
    delete process.env.NEXTAUTH_URL;
    const userId = "user-a";
    const providerToken = "synthetic-oauth-token";
    for (const origin of ["http://localhost:3000", "https://projectx.example"]) {
      const name = origin.startsWith("https") ? "__Secure-authjs.session-token" : "authjs.session-token";
      const token = await encode({ token: {userId, githubAccessToken: providerToken}, secret, salt:name });
      const request = new Request(origin, {headers: {cookie: name + "=" + token}});
      assert.equal(await githubAccessToken(request, userId), providerToken);
      assert.equal(await githubAccessToken(request, "user-b"), null);
      assert.equal(await githubAccessToken(new Request(origin,{headers:{authorization:"Bearer "+token}}),userId),null);
      assert.equal(await githubAccessToken(new Request(origin,{headers:{cookie:name+"=corrupt"}}),userId),null);
      const chunked = new Request(origin,{headers:{cookie:name+".0="+token.slice(0,100)+"; "+name+".1="+token.slice(100)}});
      assert.equal(await githubAccessToken(chunked,userId),providerToken);
    }
    process.env.AUTH_URL = "https://projectx.example";
    const secureName = "__Secure-authjs.session-token";
    const token = await encode({ token: {userId, githubAccessToken: providerToken},secret,salt:secureName});
    assert.equal(await githubAccessToken(new Request("http://localhost:3000",{headers:{cookie:secureName+"="+token}}),userId),providerToken);
  } finally {
    for (const key of ["AUTH_SECRET","AUTH_URL","NEXTAUTH_URL"]) {
      if (before[key]===undefined) delete process.env[key]; else process.env[key]=before[key];
    }
  }
});
