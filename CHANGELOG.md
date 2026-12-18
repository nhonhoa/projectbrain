# Changelog

All notable changes to `pbrain` are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.20.0] - 2026-12-19
### Added

- Packs: a pack in an `extends` repo with `merge: append` is added after the pack of the same name ("Additions (<repo>)", "private share" in a public project) instead of replacing it; a pack hidden because an earlier `extends` repo replaces it, or an append with nothing to join, is reported by `pbrain packs list` and `pbrain check`.
- Rule ids: a list item ending with `{#slug}` is rule `<pack>/<slug>`, written as `(#slug)`; `pbrain packs show` lists ids with fingerprints, `pbrain.packs.rule_fingerprint` returns one.
- `[[packs.override]]` in `pbrain.toml` (`rule`, `action` replace|drop, `text`, `reason`, `approved`, `seen`): sync writes the project's departure with its reason in place of the rule; `pbrain check` errors on an override that names no rule or lacks a reason (and sync then writes nothing), and reports drift until `pbrain packs confirm <pack/slug>` records the reviewed fingerprint.
- Rule pack `menu-registry`: declare every page once in a menu registry that drives the navbar, the user guide and a permission-filtered quick search; a Django project uses `hub_features.nav` (hub-features 0.2.0) instead of writing one, and one test (`assert_nav_consistent`) keeps routes, permissions and menu in step.

### Changed

- `packs.pack_file` takes the config as first argument.

## [0.19.1] - 2026-12-10
### Fixed

- `test-speed` pack: the xdist hook `pytest_xdist_auto_num_workers` must be decorated `@pytest.hookimpl(optionalhook=True)`, otherwise pytest aborts with "unknown hook" wherever pytest-xdist is not installed (CI); test dependencies are declared once as a `test` extra that CI and developers both install.
- `pbrain check`: errors on a `conftest.py` whose `pytest_xdist_*` hook lacks `optionalhook=True`.
- This repo's CI and Release workflows install `.[test]`; they had failed since the pack was applied, so v0.18.2 and v0.19.0 have no GitHub Release.

## [0.19.0] - 2026-12-10
### Added

- Rule pack `dev-mode`: wire a Django project to the shared `hub-features` release gate (dev, pilot, public) and dev mode instead of writing one; seven integration steps and rules that keep the gate honest (dev mode grants no permission, every URL classified by a mandatory test, secondary URLs in the same feature, dev mode in `conftest` rather than a looser gate, hide UI only, optional-app seed migrations safe when the app is off, evidence note on status change).

## [0.18.2] - 2026-12-09
### Changed

- `test-speed` pack: Django `--parallel` without a number or `auto` takes every CPU, so the number comes from the script that starts the tests (and `tblib` for worker errors); small suites (under about a minute) use the hasher only; file-based SQLite test databases get one file per worker; load-sensitive process and timing tests carry a `serial` marker and run in their own pass.

## [0.18.1] - 2026-12-09
### Changed

- `test-speed` pack: the xdist worker count is never fixed; run `-n auto` and let `pytest_xdist_auto_num_workers` in the root conftest pick physical cores x free CPU, capped by an environment variable and at least 1. Django's own runner gets a number computed the same way.

## [0.18.0] - 2026-12-09
### Added

- Rule pack `test-speed`: measure before optimizing, a cheap password hasher in the test session, pytest-xdist for full runs (never `-n` in `addopts`), a registered `slow` marker with tiers (inner loop, before commit, before merge), and separate test database names for concurrent agents. The hasher is set where the runner always loads it, never behind a check on `sys.argv`, and confirmed by a timing.

## [0.17.3] - 2026-12-06
### Changed

- `sdk` pack rule 8: an app that uses another project's private SDK carries prebuilt wheels and an offline requirements file in its own repo, so a git user without access to the provider's repo still builds and runs every feature (wheel from the release tag, never editable, checked in a clean virtualenv).

## [0.17.2] - 2026-12-06
### Changed

- `api` pack: a change that reaches another project's client is agreed with that client first (change note per route, their integration run, behavior changes behind a flag, sunset clock starts after they confirm).

## [0.17.1] - 2026-12-06
### Changed

- `pdk` pack: capabilities are required (abstract, checked at load, never an error at call time) or optional (declared; the host hides the screens, menu entries and actions of an instance whose plugin lacks it). `generalize` pack: an optional feature is off by default.

## [0.17.0] - 2026-12-06
### Added

- Rule pack `api`: before adding an HTTP endpoint or MCP tool, find, reuse or extend an existing one; one resource has one path and one business rule has one implementation (the duplicate calls the owner and is retired); a route and tool catalog generated from the app and checked by a test makes growth visible.
- `sdk` pack: the version in code, `pyproject.toml`, tag and CHANGELOG agree; breaking changes are announced to consumers; upgrade steps for an app; tests of the last release keep passing; adapters import without their framework; a shared client session.

### Changed

- `generalize` pack: members of one kind share one business, so shared first and local only when it cannot be generalized; the shared layer answers "not available" by default.
- `pdk` pack: an unknown manifest field is rejected with a hint for the likely typo; a missing capability yields one typed "not available" result and callers never branch on a plugin's name.

## [0.16.0] - 2026-12-06
### Added

- Public repositories: `[privacy] public = true` (`pbrain init --public`) makes `pbrain check` fail on changed files that name a private term, and a commit-msg hook check the message. Terms come from `~/.pbrain/private-terms.txt`, `private-terms.txt` of each `extends` repo and the other registered projects, never from the public repo; `[privacy] allow` exempts names. `pbrain privacy scan [--history]` audits files or every blob, path and message in git; `pbrain privacy replacements` writes a `git filter-repo --replace-text` file.
- `pbrain.local.toml` (git-ignored) adds machine-local `extends` entries; in a public repo `pbrain init --extends` writes there so the private knowledge repo is never named in a commit.

## [0.15.0] - 2026-12-06
### Added

- Rule packs `pdk` (contract, compatibility, tests, isolation and the four placement levels for a plugin kit and its host) and `sdk` (layers, errors, security, versions and two-sided tests for a client SDK and its API); `generalize` points to `pdk` when the sibling modules are plugins and now says when to generalize before a second user exists. `sdk` covers API evolution (additive only, stable error codes), vendored copies, and where a launch code travels.

## [0.14.0] - 2026-12-06
### Added

- `pbrain packs list|show|add|remove|sync`: opt-in shared rule packs (`core`, `refactor-safe`, `generalize`, `data-safety`, `web`), chosen in `[packs]` of `pbrain.toml`. `core` goes into the rule file between markers; the others become files under `docs/agent-rules/` linked with the situation in which to read them. `extends` repos can add packs in `packs/`. Projects only change on `sync`; session start and `pbrain check` say when one is waiting. `pbrain init --packs NAMES` and a last wizard question choose packs while installing.

## [0.13.0] - 2026-12-04

### Added

- Session start tells a project whose pbrain is behind how to upgrade. The newest released version known on the machine is the higher of the versions seen running from non-editable installs and the highest `vX.Y.Z` tag of a registered pbrain checkout (cached an hour in `~/.pbrain/latest.json`, no network); the one-line hint names the requirements file holding the pin and the `pip install` command for the project's own interpreter. Editable checkouts get no hint.

## [0.12.1] - 2026-12-04

The same features as 0.12.0, whose tag was pushed with a failing test and never published as a GitHub Release: install 0.12.1.

### Fixed

- A test fixture of the copy marks was joined into one literal by the formatter, so the repository itself carried marks and the "no copy marks in this repo" test failed.

## [0.12.0] - 2026-12-04

### Added

- `pbrain map [SYSTEM] [--json] [--packages] [--html FILE]`: a project-level map of how systems link, read from `links.toml` in the project and in its `extends` knowledge repos (`[[system]]` with id, name, kind, group, desc, where, `hide`; `[[link]]` with from/to as a name, a list or `*`, via, kind). Package links come from the consumers scan. `--html` writes one self-contained interactive page (force layout coloured by group, search, filter by link kind, side panel with "uses" and "used by"); `pbrain serve` shows it at `/map`.
- The session-start hook adds one line with what the current project uses and what uses it, from `links.toml` only.
- `pbrain consumers` lists files copied or ported from a shared package: a comment `ported-from: <package> [<file>] [@<version>]` makes the file a `copy:` entry with current/behind/ahead against the latest version, also counted in the `pbrain check` warning.

### Fixed

- `pbrain consumers` no longer counts a package name inside a comment as a usage.

## [0.11.0] - 2026-12-04

### Added

- `pbrain consumers [PACKAGE ...] [--json]`: which registered projects use a shared package, found by scanning (pins in requirements and pyproject, the version installed in the venv, imports and template/static references in tracked files), with drift against the latest source version and the project's test command (new optional `test` key in `pbrain.toml`). What scanning cannot see goes in the machine-local `~/.pbrain/consumers.toml`. `pbrain check` in a publishing repo warns when a package directory changed and names where to check for regressions.
- `pbrain onboard rules --approve ID` applies low-confidence moves. A rule file still over budget after the planned changes gets an `OVER` line naming the two ways out: approve items, or raise `[rules] max_tokens`.
- Rule-file sections that copy an existing repo document are flagged in the onboarding plan and brief (`duplicate of <path> (N% of lines)`); the new `link` action removes such a section and points the moved block at the existing file, writing no new file.
- `pbrain init` detects the wiki language (Vietnamese for now) from the project's documents and writes `[wiki] lang` when it creates `pbrain.toml`. It also notes when the project's venv has no pbrain, with the pip command to install it there.

### Fixed

- `pbrain check` and `pbrain cases` run again under the project's own Python (PBRAIN_PYTHON, else its `venv`/`.venv`/`env`) when that has pbrain installed, so a machine-wide `pbrain` no longer fails on the project's dependencies (such as Django). Set `PBRAIN_NO_REEXEC=1` to stay in the current interpreter. A case file whose code cannot be imported is now one `ERROR` line, not a traceback.

## [0.10.0] - 2026-12-03

### Added

- Skill aliases (skillkit 0.2.0): `aliases = ["sam"]` in a skill's `skill.toml` builds a small forwarding skill per agent, installed by `skillkit install` and shipped in the Claude Code plugin. On Claude Code it sets `disable-model-invocation`, so it costs no context. `subagent-model-routing` 0.3.0 gets `/sam`.
- Porting skills to new coding agents: skillkit knows Codex, Copilot CLI, OpenCode and Grok Build (detection only). `skillkit status` and `skillkit install` print a `port` line when one is installed without a build, and `skillkit port <skill> --agent <name>` prints the procedure the agent follows to port, test and share the skill.
- `AGENTS.md` at the repository root for agents that do not read `CLAUDE.md`.

## [0.9.0] - 2026-12-03

### Added

- Onboarding slims agent rule files (CLAUDE.md, AGENTS.md, GEMINI.md and their `@imports`): sections not needed on most tasks move to the wiki, `docs/specs/`, a nested rule file or `docs/`, and the rule file keeps a generated `pbrain:moved` block of when-to-read links, so agents without pbrain still find the moved knowledge. `pbrain onboard rules` shows the diff; `--write` applies it with a backup.
- `pbrain check` reports broken links in a `pbrain:moved` block (error) and rule files over `[rules] max_tokens` (warning, default 2500).
- New `[rules]` table in `pbrain.toml` (`max_tokens`).

## [0.8.0] - 2026-12-03

### Added

- Onboarding for existing projects: `pbrain init` can bring an already-established codebase under pbrain, with a guide and brief for a sub-agent that reverse-engineers the first wiki pages.
- agentmemory integration: when agentmemory is configured, hooks tell the agent how work is split between the wiki and agentmemory.
- `skillkit` (`packages/skillkit`), a standalone tool that keeps one source per agent skill and generates and installs per-agent builds (Claude Code and Antigravity/agy) from it.
- `herdr` skill for cross-pane / cross-workspace messaging between coding agents, with a per-task peer model, published as a Claude Code plugin and as an agy skill, plus a marketplace entry.
- `pbrain setup` now installs the herdr skill, and asks about herdr when installing the skills on their own.
- pbrain now keeps its own wiki and installs its own hooks.
- Versioned releases: this changelog, a CI workflow (Linux and Windows, Python 3.11 and 3.13) and a release workflow that publishes a GitHub Release for every `v*` tag. Install a tag (`@v0.8.0`) rather than `main`.

### Changed

- `subagent-model-routing` 0.2.0: delegate-first mode when the skill is invoked by name; a single copy is now linked into each agent instead of being copied.
- agy hooks report back to the agent and never block writes.
- Skills under `plugins/skills/` are built from a single source directory per skill; the Claude and agy variants are generated.

### Fixed

- `herdr` 0.1.1: restored the full `SKILL.md` body and fixed review findings in `herdr-comm.ps1`.
- `subagent-model-routing` README: corrected the agy junction path (stray control byte).

## [0.7.0] - 2026-12-03

### Added

- Generated topic index for the wiki, reference blocks on pages, and hooks that keep both in sync (`pbrain wiki sync`).
- Antigravity (agy CLI) support: hooks and edit guard.
- `subagent-model-routing` skill for Claude Code (plugin and marketplace manifest) and for agy, installed by `pbrain setup`; the plugins are independent of pbrain. Release 0.1.1 prefers effort `high` only when nothing checks the result.

### Changed

- The review page reflects the new wiki index and reference blocks.

## [0.6.0] - 2026-11-27

Version 0.5.0 was never tagged; its changes are included here.

### Added

- Review page runs on its own: `pbrain setup` and `pbrain serve` (daemon), with a project registry at `~/.pbrain/projects.json`.
- `pbrain init --extends` links a project to a shared wiki store, with interactive prompts on a terminal.
- `pbrain init` wizard on a terminal that detects source roots, the rules file and git, plus `--yes` to accept defaults.

## [0.4.2] - 2026-11-26

### Changed

- A finished page sitting in `_inbox` is shown as a single review item, with a button to move it into the wiki.

## [0.4.1] - 2026-11-26

### Added

- `skip_files` setting to exclude test modules.

### Changed

- Behavior cases are resolved relative to `--root`.

### Fixed

- Behavior covers now recognize constants.

## [0.4.0] - 2026-11-26

### Added

- `pbrain scan` for scheduled runs; the review page shows the last scan and marks new items.

## [0.3.0] - 2026-11-25

### Added

- Review page Read mode: browse every wiki page, with links between pages.

## [0.2.4] - 2026-11-25

### Fixed

- Review page tells a lost connection apart from a missing source.

## [0.2.3] - 2026-11-25

### Changed

- Review page opens sources in place; references like "item 12" link to that item.

## [0.2.2] - 2026-11-25

### Changed

- Review page address bar names the open item (`#project/item`) so it can be linked.

## [0.2.1] - 2026-11-25

### Changed

- Review page gives per-item guidance, renders tables, and queues only pages that need a decision.

## [0.2.0] - 2026-11-25

### Added

- `pbrain review`: a local page to clear pending wiki decisions.
- MIT license.

## [0.1.1] - 2026-11-25

### Changed

- `pbrain wiki confirm` records a fingerprint of the confirmed code and accepts page names as well as paths.

## [0.1.0] - 2026-11-24

### Added

- Initial release: wiki lint, behavior cases, reuse index and guard, hooks, `pbrain check`, `pbrain init`, and `extends`.

[Unreleased]: https://github.com/nhonhoa/projectbrain/compare/v0.11.0...HEAD
[0.11.0]: https://github.com/nhonhoa/projectbrain/compare/v0.10.0...v0.11.0
[0.10.0]: https://github.com/nhonhoa/projectbrain/compare/v0.9.0...v0.10.0
[0.9.0]: https://github.com/nhonhoa/projectbrain/compare/v0.8.0...v0.9.0
[0.8.0]: https://github.com/nhonhoa/projectbrain/compare/v0.7.0...v0.8.0
[0.7.0]: https://github.com/nhonhoa/projectbrain/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/nhonhoa/projectbrain/compare/v0.4.2...v0.6.0
[0.4.2]: https://github.com/nhonhoa/projectbrain/compare/v0.4.1...v0.4.2
[0.4.1]: https://github.com/nhonhoa/projectbrain/compare/v0.4.0...v0.4.1
[0.4.0]: https://github.com/nhonhoa/projectbrain/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/nhonhoa/projectbrain/compare/v0.2.4...v0.3.0
[0.2.4]: https://github.com/nhonhoa/projectbrain/compare/v0.2.3...v0.2.4
[0.2.3]: https://github.com/nhonhoa/projectbrain/compare/v0.2.2...v0.2.3
[0.2.2]: https://github.com/nhonhoa/projectbrain/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/nhonhoa/projectbrain/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/nhonhoa/projectbrain/compare/v0.1.1...v0.2.0
[0.1.1]: https://github.com/nhonhoa/projectbrain/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/nhonhoa/projectbrain/releases/tag/v0.1.0
