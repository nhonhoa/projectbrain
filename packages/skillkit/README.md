# skillkit

Build agent skills from **one source per skill** and install them for each coding agent. A separate
tool next to `pbrain`: neither imports the other. Python 3.11+, standard library only.

## Why

The same skill often has to reach several agents (Claude Code, Antigravity `agy`). Copying it per
agent lets the copies drift; one hand-made copy cannot say the few things that really differ (tool
names, model names). skillkit keeps what is shared in one place and only the differences per agent.

## Layout of a skill

```
plugins/skills/<skill>/
  src/                    # the only place you edit
    skill.toml            # name, version, agents, description (+ per agent), plugin metadata
    SKILL.md              # shared text with agent blocks, no front matter
    references/ scripts/  # shared files
    <agent>/...           # files only that agent gets (replace a shared file of the same path)
  claude/                 # generated, committed: skills/<name>/, skills/<alias>/ + .claude-plugin/plugin.json
  agy/                    # generated, committed: skills/<name>/, skills/<alias>/
  codex/                  # generated for skills supporting Codex, same layout as agy/
```

In `.md` files, text only some agents get goes in a block; markers on their own lines vanish with
their lines, inline markers vanish alone:

```
<!-- agent: claude -->
On every `Agent` call, pass `model` and `effort`.
<!-- /agent -->
<!-- agent: agy -->
On every `invoke_subagent` call, pass `Model`.
<!-- /agent -->
Continue with `<!-- agent: claude -->SendMessage<!-- /agent --><!-- agent: agy -->send_message<!-- /agent -->`.
```

Generated folders are committed so `/plugin install` from a marketplace and a plain copy keep working
without skillkit. Never edit them: `skillkit check` fails when they differ from the source.

## Aliases

A skill can declare short names in `skill.toml`:

```toml
aliases = ["sam"]
```

The user then types `/sam <args>` instead of `/subagent-model-routing <args>`. Most agents expose every
skill as a `/skill-name` command, so an alias is a tiny generated skill folder
(`<agent>/skills/sam/SKILL.md`) telling the agent to load and follow the real skill. Aliases are
committed build output, so `/plugin install` carries them, and `install`, `status` and `build` treat
them like the skill itself (reports read `sam (alias of subagent-model-routing) [claude]`). Names are
lowercase `[a-z0-9-]+` and must not clash with a skill or another alias. Per agent, `alias_front_matter`
adds front matter (claude: `disable-model-invocation: true`, so the alias is user-invocable only and
its description stays out of the model context) and `arguments` is the placeholder for the user's
arguments (claude: `$ARGUMENTS`; agy documents no substitution, the arguments arrive with the message).
`build` removes the folder of an alias dropped from `skill.toml`, and only generated alias folders.

## Agents

What differs per agent is declared once, in `skillkit/config.py`, and can be overridden in
`skillkit.toml` under `[agents.<name>]`:

| Agent | Installs into | Mode | Extra |
|---|---|---|---|
| `claude` | `~/.claude/skills` | link (junction / symlink) | `.claude-plugin/plugin.json` |
| `agy` | `~/.gemini/config/skills` | copy, refreshed by every build | |
| `codex` | `~/.agents/skills` | copy, refreshed by every build | Invoke with `$skill-name` or `$alias` |

`agy` gets a copy because on Windows it does not load a skill folder reached through a junction,
and a hard link cannot cross drives. Per agent you can also set `home` (a folder whose existence shows
the agent is installed), `alias_front_matter` (a table) and `arguments`.

Known, not yet ported (detection only, in `KNOWN_AGENTS`): `copilot` (`~/.copilot` or `$COPILOT_HOME`, `~/.copilot/skills`),
`opencode` (`~/.config/opencode/skills`), `grok` (Grok Build, `~/.grok/skills`). opencode and grok also
read `~/.claude/skills`, and codex/copilot/opencode/grok read `~/.agents/skills`, so Claude builds may
already reach them, but with Claude-specific tool names: a port with its own agent blocks is still
needed. They are not buildable on purpose; the agent itself ports and tests with `skillkit port`.

### Port detection

`skillkit status` (and `install`) end with one line per agent that is installed on the machine (its
home exists) but has no build of some skill, either an agent skillkit does not support yet or a
supported one a skill does not list:

```
port     codex is installed (~/.codex) but has no build of: herdr; run: skillkit port <skill> --agent codex
```

It never changes the exit code. `skillkit port <skill> --agent <name>` prints the procedure (also
`skillkit/templates/port.md`) with what is known about the agent; run it from inside that agent.

## Commands

Run from anywhere inside a repository that has a `skillkit.toml`:

```
pip install -e packages/skillkit      # or: python -m skillkit with PYTHONPATH=packages/skillkit
skillkit build [skill...]             # render src/ for every agent; refresh copies installed earlier
skillkit check [skill...]             # exit 1 when a generated folder differs from its source
skillkit install [skill...] [--agent A] [--dry-run] [--yes]
skillkit status [skill...] [--agent A]   # also prints `port` lines for unported agents
skillkit port <skill> --agent A         # print the guide to port a skill to agent A
```

`install` links or copies each skill into each agent's folder. A folder skillkit did not create is
moved to `~/.skillkit/backup/<agent>/` first, never deleted. A link left where a copy is needed (or
the reverse) is replaced. `install` refuses to run while `check` fails, so nothing points at a stale
build.

A skill that drives a tool declares it in `skill.toml`; `install` checks that the command is on
PATH, and when it is not, prints the `install` hint and asks whether to install the skill anyway
(`--yes` installs without asking; without a terminal the skill is skipped):

```toml
[[requires]]
command = "herdr"
install = "https://github.com/herdrdev/herdr"
```

`skillkit.toml`:

```toml
skills_dir = "plugins/skills"            # default: skills
# backup_dir = "~/.skillkit/backup"
# [agents.agy]
# install_dir = "~/.gemini/config/skills"
# mode = "copy"
```

License: MIT.
