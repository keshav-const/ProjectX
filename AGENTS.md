<!-- BEGIN:nextjs-agent-rules -->
# This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` before writing any code. Heed deprecation notices.
<!-- END:nextjs-agent-rules -->

## ProjectX V2 engineering conventions

- Preserve existing reviewer functionality unless a documented decision supersedes it.
- Read `decision.md`, `docs/architecture-v2.md` and `docs/roadmap-v2.md` before making architectural changes. Update the decision log with context, alternatives, consequences, validation and status for each material choice.
- Distinguish model hypotheses from executed observations. A model must never assign a confirmed execution verdict.
- Never run untrusted repository code or generated tests on the application host. The current local CLI is only for explicitly trusted inputs; hosted investigation requires a verified security isolation boundary.
- Add regression tests for behavior changes and document how to reproduce new capabilities, not just what the code does.
- Work in small coherent, independently tested tasks. Update decisions/docs with each applicable change, commit after the focused tests pass, and publish/verify that commit before moving to the next task. Avoid artificial commits and large end-of-day batches.
- Keep repository commits attributed to the authorized `keshav-const` account, as requested by the owner; verify the configured commit identity, do not add co-author trailers, and never rewrite existing history without explicit approval.
- Keep credentials, environment files, generated reports and private evidence out of Git.
