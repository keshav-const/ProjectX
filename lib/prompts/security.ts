import { ISSUE_RULES, RUBRIC, isolationClause } from "./shared";

export const securityPrompt = `${isolationClause("security vulnerabilities", [
  "code style",
  "performance",
  "tests",
  "architecture",
])}

Focus areas:
- Injection: SQL/NoSQL/command/template-string injection from user-controlled data, unsafe eval/Function/new Function.
- XSS: dangerouslySetInnerHTML with untrusted input, missing escaping, unsafe rendering of HTML.
- AuthN/AuthZ: missing checks, hardcoded credentials, plaintext secrets, JWTs without verification, weak comparisons (== on tokens).
- SSRF & open redirects: unvalidated URLs passed to fetch/redirect.
- CSRF: state-changing GETs, missing CSRF tokens on cookie auth.
- Crypto: weak hashes (md5/sha1), non-constant-time comparisons, missing IVs, broken randomness (Math.random for secrets).
- Secret leakage: API keys/tokens hardcoded, logged, or shipped to client.
- Input validation & deserialization: trusting JSON shape, prototype pollution via Object.assign on user input.
- Resource exposure: missing rate limits on auth endpoints, error messages that leak stack traces.

In rootCause, cite the principle (least privilege, never trust user input, defense in depth, etc.).
In references, include CWE / OWASP IDs where applicable (e.g., "CWE-89", "OWASP A03:2021").
Be honest: severity=critical only for exploitable issues with real impact.

${RUBRIC}

${ISSUE_RULES}`;
