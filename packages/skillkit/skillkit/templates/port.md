# Port the skill `{skill}` to the agent `{agent}`

What is known about `{agent}`:

{facts}

Steps. You are `{agent}` itself, running in this repository: do them yourself and test as you go.

1. Read the docs above. Confirm: the user-global skills folder; whether it loads a skill through a
   link or junction; the front matter it accepts; whether it substitutes `$ARGUMENTS` in a skill body.
2. For a new agent, declare it in `DEFAULT_AGENTS` (skillkit/config.py) with `install_dir`, `mode` (`link`
   only if the docs say links work; otherwise `copy`), `home`, `alias_front_matter` and `arguments`.
   Move it out of `KNOWN_AGENTS`. Add it to the agents table in packages/skillkit/README.md.
3. Add `{agent}` to `agents` in `plugins/skills/{skill}/src/skill.toml`. Read the skill's `claude`
   and `agy` blocks to see what differs per agent; add `<!-- agent: {agent} -->` blocks and
   `description_by_agent` where tool names, model names or subagent calls differ.
4. Run `skillkit build`, then `skillkit check`, then
   `python -m pytest packages/skillkit/tests tests/test_skills_built.py`.
5. Run `skillkit install {skill} --agent {agent}`, start a new `{agent}` session and test: the skill
   triggers on a request matching its description; explicit invocation of `{skill}` works in
   that agent's native syntax; every alias works; the
   agent-specific instructions name tools that exist in `{agent}`. Record what you tested.
6. Update the wiki page on agent support (docs/wiki) and run `pbrain check`. Bump the skill's
   version. Show the user the diff and ask before committing and pushing; share it through git
   (a PR or a push, per this repository's rules).
