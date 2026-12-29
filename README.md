# claude-skills

A collection of shared [Claude Code](https://code.claude.com) skills.

**Version 1.4.0** — see [CHANGELOG.md](CHANGELOG.md) for what's in this release.

Skills live under `.claude/skills/`, one folder per skill. Output styles live under
`.claude/output-styles/`, one `.md` file per style — these install differently from
skills, see [Output styles](#output-styles). Runtime behaviour is constrained by the
shared `settings.json` deny-list.

## Included skills

| Skill | What it does |
| --- | --- |
| [`brief-to-mockups`](.claude/skills/brief-to-mockups/) | Turns a product brief (with functional requirements) into a set of mockups backed by a single, locked style guide. Produces a stack-agnostic single-file HTML showcase where every screen element traces back to an FR. Sits upstream of the build lane — `mockup-to-blade` (bespoke) and `mockup-to-filament` (Filament). |
| [`mockup-to-blade`](.claude/skills/mockup-to-blade/) | Turns an HTML mockup into a production **bespoke** Laravel UI (Blade/Livewire) that matches the mockup closely — decomposing a showcase into routes, classifying surface vs mechanism, extracting presentational Blade components with verbatim classes, locking design tokens/contracts/copy, and enforcing parity + coverage gates. The bespoke build lane; Filament surfaces go to `mockup-to-filament`. |
| [`mockup-to-filament`](.claude/skills/mockup-to-filament/) | Turns an HTML mockup into a production **Filament** admin/CRUD UI with fidelity to the design without hand-copying its markup — classifying screens to native Filament constructs, scaffolding resources/pages and a theme, and mounting bespoke Livewire in Filament chrome for custom surfaces. Fidelity is a shared *theme*, not shared markup (`fi-*` is themed, never hand-extracted). The Filament build lane; bespoke surfaces go to `mockup-to-blade`. |
| [`laravel-dtos`](.claude/skills/laravel-dtos/) | Reviews a Laravel/PHP codebase (or a scoped subset) and replaces long, repeated argument lists — data clumps, primitive obsession — with Data Transfer Objects / value objects that carry semantic meaning. |
| [`solid-spec`](.claude/skills/solid-spec/) | Surveys PHP, Laravel, and JavaScript (incl. JS in Blade/HTML) for SOLID violations, then writes a cpm-compliant refactor specification under `docs/specifications/` that downstream skills (epics, do, ralph) can pick up. |
| [`nova-to-filament`](.claude/skills/nova-to-filament/) | Audits a Laravel Nova app and all its customisation against a fixed taxonomy of Nova primitives, then emits a cpm-compliant migration spec under `docs/specifications/` (feeding `/cpm-next:plan`) that maps every primitive one-to-one onto a specified FilamentPHP version. Built from a reconciliation ledger with a hard gate; flags anything unmappable as `needs-human`/`[rebuild]` rather than faking a mapping. Plans the migration — it does not perform it. |
| [`prune-comments`](.claude/skills/prune-comments/) | Reviews every comment across first-party source from the cwd down (dependency trees, build output, minified and generated files excluded) and keeps only those that describe the code as it is now and say something the code cannot. Deletes history (change narration, dates, `@author`/`@since`, fixed-in ticket refs), restatement, commented-out code, notices aimed at coding agents and session residue; rewrites the rest to the present-tense fact. Two modes: reports for approval in batches by default, or **sweeps** straight through on request and leaves the diff as the review. Comments-only diffs either way, and licence headers, tool directives and type-carrying docblock tags are never touched. Ships a heuristic multi-language scanner (`scripts/find_comments.py`). |
| [`markdown`](.claude/skills/markdown/) | Produces HTML-safe markdown with correct hard line breaks. Ships an optional `PostToolUse` hook that reformats `.md` files under `docs/` in place (opt-in via `settings.json`). |
| [`code-to-uml`](.claude/skills/code-to-uml/) | Maps how a subject moves through one or more repositories from the real code, then builds a self-contained HTML artifact of hand-authored SVG UML activity and sequence diagrams (plus optional system-context and data-model panels). No Mermaid (available, but its auto-layout can't hold the emphasis these diagrams depend on) and no CDN renderer (blocked by the Artifact CSP). |
| [`stakeholder-rewrite`](.claude/skills/stakeholder-rewrite/) | Rewrites a technical document into a plain-language version for a non-technical audience — board, trustees, funders, service managers, the public — using ASD-STE100 Simplified Technical English as the discipline. Applies the STE rules that remove ambiguity and relaxes the maintenance-manual register a governance paper doesn't need. Labels output "plain-language, STE-informed" unless genuine compliance is checked, and preserves every figure, date, and caveat exactly. |
| [`operator-rewrite`](.claude/skills/operator-rewrite/) | The operational sibling of `stakeholder-rewrite`: rewrites a technical document for the people who *run* the thing — front-line staff, process owners, new starters — as a user guide, quick reference, runbook/SOP, or "what changes for you" note. Where the sibling strips detail, this *protects* every rule, state, exception, and sequence, extracting an operational spine first and gating on "did every rule survive?". Applies STE's procedural machinery in full (its home turf). Reuses the sibling's ASD-STE100 references by path. |
| [`show-me`](.claude/skills/show-me/) | **User-invoked only** (`disable-model-invocation`, plus a Step 0 subagent refusal — the carry-back needs a live channel to the user). Explains the most recently posed question, position, or statement as a self-contained visual artifact — one-sentence answer, hand-authored SVG diagrams chosen for what's actually confusing (no Mermaid, matching `code-to-uml`), trade-offs presented fairly — then carries every fork the artifact names back into the session as an `AskUserQuestion` so understanding converts into a decision. Grounds anything repo-related in real code; refuses to manufacture a decision where the artifact presents none. |
| [`research`](.claude/skills/research/) | **User-invoked only** (`disable-model-invocation` + Step 0 subagent refusal — narrow: subagents may gather *within* an invoked session, but never own one). Runs research sessions into a **research notebook** — a directory of dated `YYYY-MM-DD-subject-slug` sessions plus a generated `INDEX.md`. Four modes: new session, continue an existing one, enquire read-only across the corpus, and list. Resolves the notebook root before writing anything (explicit path → `$RESEARCH_NOTEBOOK` → the cwd if it looks like a notebook → a `research/`/`docs/research/` folder in the project → ask) and never scaffolds dated directories into a codebase by guess. Ships session templates and a read-only `scripts/index-rows.sh` that regenerates the index. |
| [`explain-skill`](.claude/skills/explain-skill/) | **User-invoked only** (`disable-model-invocation` + Step 0 subagent refusal). Explains one or more named skills or plugins as a single one-page artifact — badges for who may invoke it, a real options table, an inline-SVG behaviour flow with the gates marked, and a worked input/output example (an artifact-producing skill gets its output embedded as a captioned facsimile). Resolves each target from disk and reads the file rather than recalling it; invents no flags, and labels every illustrative example. Nav bar in the header only when two or more targets are given. |
| [`terse`](.claude/skills/terse/) | Toggles the **Terse** output style on or off by flipping the `outputStyle` key in your Claude Code settings ("off" is the built-in `default`). Ships the style itself at [`.claude/output-styles/terse.md`](.claude/output-styles/terse.md) — answer-first, minimal-prose replies with full detail on request; brevity governs the report, never the work. Requires the output-style install step (see [Output styles](#output-styles)). |
| [`cloud-environments`](.claude/skills/cloud-environments/) | Creates, checks and removes Laravel Cloud environments (on-demand previews, staging, production) from a manifest kept in the repository, and shows each change as a diagram for approval first. Repo-agnostic. Ships PHP scripts and a stub-backed test suite (`scripts/run-tests.sh`). |
| [`assess-for-laravel-cloud`](.claude/skills/assess-for-laravel-cloud/) | Assesses an existing Laravel application for a move to Laravel Cloud and produces a sized, costed proposal: the resources it needs, the size of each, a monthly cost range, and the code changes needed before the first deploy. Compares against a current VPS or Forge server. |
| [`evolving-a-cloud-app`](.claude/skills/evolving-a-cloud-app/) | Plans and carries out changes to an application already on Laravel Cloud: resizing compute, changing database engine or version, moving region, replacing a cache, and migrating queues or object storage, with reversibility and cost for each change. |
| [`herd-worktree`](.claude/skills/herd-worktree/) | Makes a working copy of a Laravel app served by Laravel Herd with its own directory, branch, URL, HTTPS certificate, databases and cache, Redis, Horizon and session names, so two copies run side by side; lists the copies; and removes a copy and everything it made once its work is merged back. Ships a standard-library Python script with a pytest suite (`uvx pytest .claude/skills/herd-worktree/tests`). |
| [`natural-voice`](.claude/skills/natural-voice/) | Writes, edits and audits text so it reads as written by a person, from a voice profile of rules with Bad/Better examples, a shared word list and a pre-send checklist. Four modes: write, edit a draft, audit customer-facing copy and graphics in a repository (report first, project style guide wins), and adapt (build a profile from another writer's samples; profiles are git-ignored). Based on [hcastro/agent-artifacts](https://github.com/hcastro/agent-artifacts/tree/main/skills/natural-voice) at `421d297` (MIT, licence in the skill folder), merged with the former `de-ai-copy` skill. |
| [`pi-check`](.claude/skills/pi-check/) | Checks whether a Claude Code skill or plugin will work in the [pi](https://pi.dev) coding agent. Read-only: loads the skill in pi without calling a model, finds the Claude-only features it really relies on, sizes it for a local model, and gives one verdict per skill (share as is, reword, needs an extension, leave in Claude). |

The three Laravel Cloud skills (`cloud-environments`, `assess-for-laravel-cloud`, `evolving-a-cloud-app`) depend on Laravel's `deploying-to-cloud` skill, which is not in this repository. It ships with the Laravel Cloud CLI: install the CLI with `composer require --dev laravel/cloud-cli` (or `composer global require laravel/cloud-cli`), then run `cloud skills:install --global` (or `--project`).

## Included output styles

| Output style | What it does |
| --- | --- |
| [`Terse`](.claude/output-styles/terse.md) | Answer-first, minimal prose. Leads with the result, one line per file touched, no preamble or recap — while explicitly exempting code, commits, documents, and plans from the brevity rule, and keeping investigation and verification at full depth. Toggled by the [`terse`](.claude/skills/terse/) skill. |

## How skills are discovered

Claude Code discovers skills exactly **one level deep**:
`<skills-dir>/<skill-name>/SKILL.md`. It does **not** recurse, so you cannot clone
this repo into `~/.claude/skills/` — the skills would end up nested too deep to be
found. Instead, clone it anywhere and point Claude at it with `--add-dir` (see below).

## Install (recommended: `--add-dir`)

`--add-dir` grants file access to a directory **and** auto-loads any
`.claude/skills/` it contains. This is the cleanest option — no copying, and
`git pull` is the entire update story.

```bash
# 1. Clone somewhere normal (NOT inside ~/.claude/)
git clone https://github.com/ninthspace/claude-skills.git ~/code/claude-skills

# 2. Make it automatic with a shell alias (add to ~/.zshrc or ~/.bashrc)
alias claude='claude --add-dir ~/code/claude-skills'
```

Reload your shell, run `claude`, and the skills below are available in every project.

To update later:

```bash
cd ~/code/claude-skills && git pull
```

> **`--add-dir` covers skills only.** It does **not** load this repo's output styles,
> so the `terse` skill will find no style to select. Either run `./install.sh` once in
> your clone as well, or symlink the style by hand — see
> [Output styles](#output-styles).

## Install (alternative: symlink into your personal skills dir)

If you would rather have the skills appear under `~/.claude/skills/` without the
alias, run the bundled installer. It symlinks each skill folder into place, **and
symlinks the output styles too**, so `git pull` keeps everything current.

```bash
git clone https://github.com/ninthspace/claude-skills.git ~/code/claude-skills
cd ~/code/claude-skills
./install.sh
```

> Note: symlink-based skill discovery is not formally documented by Anthropic. It
> works in practice, but if you hit issues, edit `install.sh` to copy (`cp -R`)
> instead of symlink — at the cost of re-running it after each `git pull`.

## Output styles

Output styles change how Claude *writes back to you*; they do not change what it
does. They install differently from skills, and the difference is easy to trip over:

- Claude Code reads output styles **only** from `~/.claude/output-styles/` or a
  project's `.claude/output-styles/`.
- `claude --add-dir` does **not** register output styles from the added directory —
  unlike skills, there is no auto-discovery path.

So `./install.sh` is the install route regardless of which option you chose for
skills. It symlinks every `.claude/output-styles/*.md` into
`~/.claude/output-styles/`. To do it by hand for a single style:

```bash
mkdir -p ~/.claude/output-styles
ln -sfn ~/code/claude-skills/.claude/output-styles/terse.md ~/.claude/output-styles/terse.md
```

Switch styles with `/output-style`, or — for `Terse` specifically — the
[`terse`](.claude/skills/terse/) skill, which flips the `outputStyle` key in your
settings for you. Symlinked output styles are honoured by Claude Code; as with
skills, swap the `ln -sfn` in `install.sh` for `cp` if your setup disagrees.

## Adding a skill

1. Create a branch.
2. Add `.claude/skills/<your-skill>/SKILL.md` (plus any supporting files).
3. Open a pull request. **All skills are reviewed before merge** — a skill can run
   bash and edit files on a teammate's machine, so review the scripts and hooks as
   you would any code.

See the [Claude Code skills docs](https://code.claude.com/docs/en/skills) for the
`SKILL.md` format.

## Adding an output style

1. Create a branch.
2. Add `.claude/output-styles/<name>.md` — a single file, with `name:` and
   `description:` front-matter. `install.sh` picks it up automatically (it globs the
   directory), so the installer needs no change.
3. Add a row to the **Included output styles** table above.
4. Open a pull request.

See the [output styles docs](https://code.claude.com/docs/en/output-styles) for the
front-matter fields, including `keep-coding-instructions`.

## Security

- **Review**: changes should land via reviewed PR; `git log` is the audit trail.
- **Runtime guardrails**: `settings.json` ships a `permissions.deny` list that
  Claude Code enforces regardless of what any skill attempts. Copy or merge it into
  your own `~/.claude/settings.json` (or your project's `.claude/settings.json`).
- **Pre-commit guard**: `.githooks/pre-commit` blocks any staged `ASD-STE100*`
  file — the `stakeholder-rewrite` standard is free but not redistributable, so it
  must never be committed here. `install.sh` activates it
  (`git config core.hooksPath .githooks`); if you install via `--add-dir` instead,
  run that command once in your clone to enable the hook.
