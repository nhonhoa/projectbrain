---
title: Data safety
summary: Keep tests and experiments away from real data and keep real data out of git.
when: running tests or scripts that touch a database, an external system or real data
---
- Before running anything, find which database and endpoints the configuration points to. An env file
  may point at production, and some modules connect at import time: override the variable explicitly
  for tests.
- Destructive tests, data repair and simulations run on a copy or a dedicated test record, never on a
  real one.
- Writes to a real database or external system, migrations and bulk updates need the user's approval.
  State what will change; for edited data, report old and new values.
- Never change stored values (enum values, keys, table or column names) without a data migration.
- Git gets no real names, phone numbers, amounts, messages or documents. Test data is invented with
  the same structure. Secrets stay in untracked env files and are never printed or logged.
