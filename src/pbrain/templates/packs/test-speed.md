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
- Full-suite runs use pytest-xdist with `-n auto`, never a fixed worker count: the machine is shared by
  agents, so the worker count follows the cores that are free right now. Implement
  `pytest_xdist_auto_num_workers` in the root conftest, decorated `@pytest.hookimpl(optionalhook=True)`
  (without it pytest aborts with "unknown hook" wherever xdist is missing): physical cores
  x (1 - CPU load sampled for about half a second), capped by an environment variable (default 8,
  since each worker needs its own test database connection), at least 1. Use `--dist worksteal`.
  Do not put `-n` in `addopts`: worker start-up makes a one-file run several times slower.
- Declare test dependencies (`pytest-xdist[psutil]`, `tblib`) once, as a `test` extra in the project's
  dependency file, and have CI and developers install that extra, not a hand-written list in each place.
  `pbrain check` fails a conftest with an xdist hook lacking `optionalhook=True`.
- Django's runner has no such hook: `--parallel` without a number, or `auto`, takes every CPU (64 on a
  big machine) and has hung runs for hours. A custom runner that rewrites "auto" does not help; the
  script that starts the tests computes the number as above and passes it. Install `tblib` so errors
  from workers are reported.
- A suite under about a minute sequentially: use the hasher only, no xdist or `--parallel`. Process
  start-up and cloning test databases make it slower (41 s sequential, 80 s parallel on one small suite).
- File-based SQLite test databases: one file per worker (suffix the worker id), or workers fail each
  other with false errors.
- Process and timing tests that break under load carry a `serial` marker and run in their own pass after
  the parallel one.
- Tests over about 30 s carry a registered `slow` marker (`--strict-markers`). Inner loop: one file or
  app. Before commit: everything except `slow`. Before merge or push: the full suite, required when the
  change touches what the slow tests cover.
- Agents running tests at the same time use separate test database names, so runs do not overwrite
  each other's test databases.
- The project's rule file lists the tiers with their commands and measured times.
