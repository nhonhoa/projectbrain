# pbrain onboarding: seed the wiki of an existing project

Printed by `pbrain onboard guide`, so it costs nothing until it is needed. Follow it step by step.

Goal: turn what the project's documents and code comments already say (business rules, decisions
and their reasons, gotchas) into wiki pages, cheaply and with every claim traceable to a source.
The wiki holds what the code does not show: do not write pages that restate the code.

Work split by cost (use the column of the agent you are):

| Step | Who | Claude Code (`Agent`: model / effort) | Antigravity (`invoke_subagent`: `Model`) |
|---|---|---|---|
| Plan, verify, status | `pbrain onboard ...` (plain code) | none | none |
| Extract candidates from one batch (`doc`, `notes` or `rules`) | one subagent per batch, in parallel | `haiku` / low | `flash_lite` |
| Re-read a batch that failed verify | one subagent | `sonnet` / medium | `flash` |
| Write the pages of one topic | one subagent per topic | `sonnet` / medium | `flash`, `Workspace: "share"` |
| Review doubtful items, only if the user agrees | one subagent | `opus` / medium | `pro` |
| Decide topics, talk to the user, final check | main session | (session) | (session) |

If a model-routing skill is installed, this table is its application here.

## 0. Preconditions

- `pbrain.toml` and the wiki skeleton exist (`pbrain init`).
- Read `<wiki>/SCHEMA.md` and the project's agent rules (CLAUDE.md / AGENTS.md / GEMINI.md): they
  fix the page language, the headings and the conventions.
- Documents are sent to a cloud model. If the project's rules say nothing about that, ask the user
  before step 2.

## 1. Plan

If the session-start message said onboarding is pending, `pbrain init` already planned it: start
from `pbrain onboard status`, and plan again only if the documents changed since. Otherwise run
`pbrain onboard plan` (`--budget 20000` for smaller batches). The plan
(`.pbrain/onboard/plan.json`) holds batches of documents (`doc`) and of code files whose comments
give a reason (`notes`), the wiki language (`lang`), and the existing pages and topics. Duplicates
and the wiki itself are left out. Agent rule files (CLAUDE.md, AGENTS.md, GEMINI.md) are never
documents; they are loaded whole into every session, so one over the `[rules].max_tokens` budget
(default 2,500, imports with `@path` counted) gets a `rules` batch of its own (see step 3b).

Tell the user in a few lines: sources, rough tokens, batches, the tokens of each rule file against
its budget, models, and that nothing is written to the wiki before step 5 and no rule file changes
before step 3b is approved. Wait for a go-ahead when the total is above about 200K tokens.

## 2. Extract (cheap, parallel)

For each batch still `todo` in `pbrain onboard status`, run `pbrain onboard brief <batch id>`: it
prints the subagent's complete prompt (sources, topics, wiki language, output file already filled
in). Pass it verbatim, prefixed with one line naming the model and why. Up to 5 subagents at a
time. Each writes only `.pbrain/onboard/candidates/<batch id>.jsonl` and reports one line.

## 3. Verify

Run `pbrain onboard verify`: fields, values, and every `quote` must occur in its `source` (case,
accents and line breaks ignored).

- Errors: give the failing batch to one stronger subagent (see the table) with the same brief plus
  the error lines; it rewrites that batch file (delete the bad file first). Rerun verify. Still failing: drop those lines and
  list them for the user. Do not loop.
- Doubts (`confidence: low` or a `doubt` field): keep them for step 6.

## 3b. Slim the rule files (`rules` batches)

A `rules` batch lists the sections of one over-budget rule file (and of its imports that are over
half the budget). `pbrain onboard brief <batch id>` gives the subagent's prompt (same cheap tier as
extraction): it classifies EVERY section as `keep` (the default when unsure: safety rules,
"never do X", build/test commands, repo conventions), `wiki`, `spec`, `nested`, `procedure` or
`link` (the section is already in an existing repo file; the plan marks likely ones "duplicate of
<file>") or `drop`, with a `when` line saying when an agent must read it. `pbrain onboard verify` checks them
(a section must not be skipped). Then:

- `wiki` items: the page writers of step 5 fill each candidate's `target` with the page path they
  wrote (edit the candidates jsonl), and the page lists the rule file under `sources:` (or
  contains the candidate's `quote`).
- Run `pbrain onboard rules`: a dry run that prints the diff of every file it would change.
  `spec`, `nested` and `procedure` text is moved word for word; `link` writes no file (the section
  is removed and the moved block points to the existing file); low-confidence items stay.
  Ask the user about them: `--approve <id> ...` applies the ones they accept. When a rule file is
  still over budget after the planned changes, the dry run prints an `OVER` line: either approve
  low-confidence ids, or, if the size is accepted, raise `[rules] max_tokens` in pbrain.toml.
- Show the user the diff and list every `drop` with its reason. Only after they agree:
  `pbrain onboard rules --write [--approve <id> ...] [--approve-drop <id> ...]` (originals are saved in
  `.pbrain/onboard/backup/`). Changed rule file since the plan: plan again.

What moves out is not lost: the rule file keeps a generated "Read when relevant" block of links,
each with its `when`, so an agent that never runs pbrain still finds and follows the moved
knowledge. `pbrain check` reports a link of that block that no longer exists.

## 4. Topics (main session)

Read the candidate titles and `topic` suggestions only. Propose a short topic list: reuse declared
topics, merge near-duplicates, about 5 to 12 for a normal project. After the user agrees, declare
them under `[wiki.topics]` in `pbrain.toml` (`slug = { title = "...", summary = "..." }`).

## 5. Write pages (one subagent per topic)

Give each subagent its topic's candidates, SCHEMA.md's rules and these instructions:

- Merge candidates that say the same thing; one page per rule, decision or gotcha, under 80 lines.
- Front matter: `topic`, `summary`, `type` from the candidate `kind`, `status: active`,
  `trust: inferred` (`agreed` only for claims from a document the user called an approved spec),
  `sources:` the source paths, `covers:` only functions the source names, `verified:` today.
- Every claim comes from a candidate; no new facts. Contradictions between sources, or between a
  source and the code, go under the gaps section, naming both sides.
- Existing pages: only add a `sources` line or a gap; never edit a decision page.
- Candidates that came from a `rules` batch (`action: wiki`): the page lists the rule file under
  `sources:` and keeps every instruction of the section (translated if the wiki language differs);
  set the candidate's `target` to the page path (edit the candidates jsonl).
- Write only its own page files, run `pbrain wiki sync`, fix what the hook reports.

## 6. Doubtful items: ask the user

Collect the doubts and the gaps the writers recorded. None: skip. Otherwise show the count and the
first titles, and ask which way to go:

1. **Stronger model review** (see the table): it reads each item with its source and the code it
   is about, and returns keep / fix (corrected text) / drop with a reason. Say it costs more than
   the extraction. Apply the answers; results stay `trust: inferred`.
2. **The user reviews by hand**: write each item as a `## <title>` section (claim, source, quote,
   why doubtful) in `<wiki>/_inbox/onboard-doubts.md`; the review page (`pbrain review`) lists them
   to file, merge or discard.
3. **Leave them** in `.pbrain/onboard/candidates/`; nothing goes into the wiki.

## 7. Finish

- `pbrain wiki sync`, then `pbrain check`: fix every error. Confirm a page only after reading it
  against the code (`pbrain wiki confirm <page>`).
- Add to `<wiki>/log.md`: `## [YYYY-MM-DD] ingest | onboarding: N pages from M sources`.
- `pbrain onboard done` (also when the user decides not to onboard): stops the session-start
  reminder.
- Report: pages per topic, items dropped, doubts and where they went, models used. Do not commit
  unless the user asks. `.pbrain/onboard/` is git-ignored; delete it when the drafts are not needed.
