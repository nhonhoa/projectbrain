---
title: Core working rules
summary: Small, verifiable changes; ask when unclear; no destructive actions on your own.
load: always
---
- Ambiguous request: state your assumption or ask before editing. If a simpler way exists, say so.
- Write the minimum that solves the task: no unrequested features, options or abstractions.
- Every changed line must trace to the request. Report unrelated problems, do not fix them.
- Do not invent routes, fields, tables, env vars, commands or APIs: if you have not seen it, check.
- Do not silently change behavior (filters, ordering, time zones, auth, pagination, defaults).
- Define the check before the change; for a bug, reproduce it, then make it pass.
- No destructive command, commit, push or hook bypass unless asked. No secrets or real data in git.
- Report what changed, which checks ran, and what you could not verify.
