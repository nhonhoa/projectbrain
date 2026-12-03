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
  claude/                 # generated, committed: skills/<name>/ + .claude-plugin/plugin.json
  agy/                    # generated, committed: skills/<name>/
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

## Agents

What differs per agent is declared once, in `skillkit/config.py`, and can be overridden in
`skillkit.toml` under `[agents.<name>]`:

| Agent | Installs into | Mode | Extra |
|---|---|---|---|
| `claude` | `~/.claude/skills` | link (junction / symlink) | `.claude-plugin/plugin.json` |
| `agy` | `~/.gemini/config/skills` | copy, refreshed by every build | |

`agy` gets a copy because on Windows it does not load a skill folder reached through a junction,
and a hard link cannot cross drives.

## Commands

Run from anywhere inside a repository that has a `skillkit.toml`:

```
pip install -e packages/skillkit      # or: python -m skillkit with PYTHONPATH=packages/skillkit
skillkit build [skill...]             # render src/ for every agent; refresh copies installed earlier
skillkit check [skill...]             # exit 1 when a generated folder differs from its source
skillkit install [skill...] [--agent A] [--dry-run] [--yes]
skillkit status [skill...] [--agent A]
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
