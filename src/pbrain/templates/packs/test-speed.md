---
title: Test speed
summary: Keep the test loop short: measure first, remove fixed per-test costs, run in tiers, parallelize the full suite.
when: a test suite takes more than a few minutes, or when adding, marking or running slow tests
---
- Measure before changing anything (`pytest --durations=20`); fix what the numbers show, not what you
  guess.
- Django: the test session uses a cheap password hasher (`MD5PasswordHasher`), set once in the root
  conftest. The default PBKDF2 costs about a second per hash, paid by every fixture that creates a user
  or logs in.
- Set the hasher where the test runner always loads it (root conftest or the test settings module),
  not behind a check on `sys.argv` or the command name: such a check silently does nothing under
  pytest. Confirm it took effect with a timing, not by reading the code.
- Full-suite runs use pytest-xdist (`-n <N> --dist worksteal`, N below the database connection limit).
  Do not put `-n` in `addopts`: worker start-up makes a one-file run several times slower.
- Tests over about 30 s carry a registered `slow` marker (`--strict-markers`). Inner loop: one file or
  app. Before commit: everything except `slow`. Before merge or push: the full suite, required when the
  change touches what the slow tests cover.
- Agents running tests at the same time use separate test database names, so runs do not overwrite
  each other's test databases.
- The project's rule file lists the tiers with their commands and measured times.
