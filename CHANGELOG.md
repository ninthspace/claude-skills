# Changelog

All notable changes to `claude-skills` are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/), and this project adheres to
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- **`pi-check`** skill — checks whether a Claude Code skill or plugin will work in the pi coding
  agent, and what it would take if not. Read-only.

## [1.4.0] — 2026-12-23

Adds `natural-voice` (which replaces `de-ai-copy`) and `herd-worktree`, and applies a prompt audit
for Claude Opus 5.6 to six skills and the Terse output style.

### Added

- **`natural-voice`** skill — writes, edits and audits text so it reads as written by a
  person, from a voice profile of rules with Bad/Better examples and a pre-send checklist.
  Imported from [hcastro/agent-artifacts](https://github.com/hcastro/agent-artifacts) at
  `421d297` (MIT). Modes: write, edit, audit (repository copy, report first) and adapt
  (build a profile from another writer's samples). Profiles are git-ignored.
- **`herd-worktree`** skill — makes, lists and removes a working copy of a Laravel app served by
  Laravel Herd, with its own directory, branch, URL, HTTPS certificate, databases and cache, Redis,
  Horizon and session names.

### Changed

- `natural-voice` takes over `de-ai-copy`'s work as its audit mode
  (`references/auditing.md`). One word list (`references/word-list.md`) serves every mode and
  profile. Em dashes: at most one per paragraph. In audit mode a project's own style guide
  overrides the profile.
- `brief-to-mockups`, `nova-to-filament`, `solid-spec` and `explain-skill` name `/cpm-next:plan`
  and `/cpm-next:do` in place of the withdrawn `/cpm:` commands.
- `nova-to-filament` and `evolving-a-cloud-app` use subagents only when the app or the output is
  large, instead of always.
- `mockup-to-filament` states its `fi-*` extraction rule without capitals; the rule is unchanged.
- The **Terse** output style asks for a few lines of prose instead of capping replies at six and
  counting them, and allows the headings a skill's closing report requires.

### Removed

- **`de-ai-copy`** skill — merged into `natural-voice`. Delete the
  `~/.claude/skills/de-ai-copy` symlink and rerun `./install.sh`.

## [1.3.0] — 2026-11-06

Three Laravel Cloud skills — `cloud-environments`, `assess-for-laravel-cloud` and
`evolving-a-cloud-app` — and `prune-comments`. The Cloud skills depend on Laravel's
`deploying-to-cloud` skill, which ships with the Laravel Cloud CLI.

### Added

- **`cloud-environments`** skill — creates, checks and removes Laravel Cloud environments
  (on-demand previews, staging, production) from a manifest kept in the repository. Works for
  any repository and organisation; no file in the skill names one.
  - `validate` checks the manifest, refusing variables Cloud injects or manages
    (`references/injected-keys.json`). `plan` reads Cloud without writing and writes an ordered,
    hashed plan to the git-ignored `.cloud/plans/`, acting only on the manifest's own
    application and the clusters and secret IDs it names; variable values are stored as
    digests. `render` draws plans as one self-contained HTML page for approval, with
    organisation-level secrets as a separate band and a dated cost estimate.
  - `apply` runs a plan only with its approved hash, refuses delete steps, any command a plan
    never emits and any secret the manifest does not allow for the kind, re-reads Cloud and
    derives the plan again first, refusing any step that differs from the derived one, and
    stops at the first failed step. A kind may override the top-level `build_command` and
    `deploy_command` (for example, seeding staging and previews but not production); `plan`
    sets each kind's commands and `verify` checks them. `verify` compares a built environment with the manifest. `remove` and `preview down`
    delete one owned environment (and its unshared schema) after a named confirmation.
    `secrets`, run in the user's own terminal, prompts for each secret's value with echo off,
    creates it tagged by application, key and class, and writes its ID into the manifest;
    `secrets status` reports each as present, missing, duplicated or unknown. No command
    reads a secret's value back.
  - Ships PHP 8.5 scripts with no dependencies, a stub `cloud` binary (fixture and stateful
    modes) and a suite, `scripts/run-tests.sh`, that refuses to run against anything but the
    stub; `scripts/check-help.php` compares every emitted command and option with the real
    CLI's help, and `scripts/agnostic-scan.sh` checks the skill for organisation-specific terms.

- **`prune-comments`** skill — reviews every comment in first-party source from the
  working directory down, including one-liners, trailing comments and docblocks, and
  keeps a comment only when it describes the code as it is now and tells a reader
  something the code cannot. Deletes history (change narration, "previously" /
  "now uses" wording, dates, `@author` / `@since` tags, fixed-in ticket refs),
  restatement, commented-out code, notices addressed to coding agents or harnesses,
  and session residue ("as requested", "Step 2 of 5"); rewrites the rest to the
  present-tense fact. A ticket or upstream ref stays when it explains a workaround
  still in the code.
  - Ships `scripts/find_comments.py`, a heuristic multi-language scanner (PHP,
    Blade, JS/TS, Vue, Svelte, CSS/SCSS, Python, Ruby, Go, Rust, Java, C-family,
    shell, YAML, SQL, HTML). Uses `git ls-files` where available so `.gitignore` is
    honoured, and hard-skips `vendor/`, `node_modules/`, build output, minified and
    generated files regardless. Reports whole-line, block and trailing comments
    (`--no-trailing`, `--min-lines N` to narrow), skips PHP `#[...]` attributes, and
    flags comments as `history` / `agent` / `scaffold` / `commented-code` /
    `preserve` as triage hints.
  - **Two modes.** *Review* (default) reports every delete and rewrite with its
    proposed replacement and applies in approved batches. *Sweep* — "just do it",
    "skip the report", "sweep it" — drops the gate and leaves the comments-only diff
    as the review surface; the never-touch list, per-comment judgement and full
    verification still apply. Nothing is committed in either mode.
  - **Two enforced outcomes**: every changed comment ends shorter or deleted, and the
    diff changes comments only — a removed trailing comment leaves its code line
    otherwise byte-for-byte unchanged — verified with `git diff -U0` plus a rescan.
  - **Never touched**: licence and SPDX headers, tool directives and pragmas,
    genuine `@generated` banners, docblock tags carrying type or contract
    information, and framework scaffold comments in `config/` and `bootstrap/`
    (offered as a separate opt-in batch).
  - `references/comment-judgement.md` carries sixteen worked cases, covering long
    blocks, change history, history wrapped around a current constraint, ticket refs
    that stay, trailing comments, one-line docblocks, attribution tags and TODOs.

- **`assess-for-laravel-cloud`** skill — assesses an existing Laravel application for a move to
  Laravel Cloud and produces a sized, costed proposal: the resources it needs, the size of each,
  a monthly cost range, and the code changes needed before the first deploy. Compares against a
  current VPS or Forge server. `reference/rates.md` holds dated Cloud rates (London and US East);
  `reference/repo-scan.md` lists what to read in the repository. Status: sketch.

- **`evolving-a-cloud-app`** skill — plans and carries out changes to an application already on
  Laravel Cloud: resizing compute, changing database engine or version, moving region, replacing
  a cache, and migrating queues or object storage, with reversibility and cost for each change.
  Status: sketch.

### Changed

- **`cloud-environments`**, **`assess-for-laravel-cloud`** and **`evolving-a-cloud-app`** state
  that they require Laravel's `deploying-to-cloud` skill, which is not in this repository. It
  ships with the Laravel Cloud CLI: `composer require --dev laravel/cloud-cli`, then
  `cloud skills:install --global` (or `--project`). The README says the same under the skills
  table.

## [1.2.0] — 2026-08-14

Two new **user-invoked** skills — `research` (migrated in from a standalone
notebook repo) and `explain-skill` — and `show-me` brought under the same
invocation lock. The common thread is the boundary: all three need a live channel
to the user, so all three now refuse to run from a subagent and take only a typed
invocation.

### Added

- **`research`** skill — migrated in from a standalone research-notebook directory,
  made portable, and locked to user invocation. Runs research sessions into a **notebook**: a directory of
  dated `YYYY-MM-DD-subject-slug` sessions plus a generated `INDEX.md`, with four
  modes (new session, continue, enquire read-only across the corpus, list). Ships
  the three session templates (`README`/`findings`/`sources`) and a read-only
  `scripts/index-rows.sh` that emits the index rows.
  - **New Step 0 — resolve the notebook root**, the substantive change the move
    required: the skill previously *was* the notebook repo and could assume the
    working directory. It now resolves explicit path → `$RESEARCH_NOTEBOOK` → the
    cwd if it looks like a notebook → a `research/` / `docs/research/` /
    `.research/` folder in the current project → ask, states which root it picked,
    and offers to make the choice durable. **Never invents a root**, so a dated
    session directory cannot be scaffolded into an application repo that merely
    happened to be the working directory.
  - Paths throughout are relative to the resolved root rather than the cwd, and the
    index script is invoked from the installed skill directory with the root passed
    as an argument (it already accepted one).
  - `scripts/index-rows.sh` — loop rewritten over a `nullglob` array instead of
    parsing `ls`, with an explicit not-a-directory error and exit 1; output verified
    byte-identical to the original against a real two-session notebook, plus the
    empty-notebook and bad-path cases.
  - **User-invoked only** — `disable-model-invocation: true` plus a Step 0 subagent
    refusal, so it takes a typed `/research` and prose like "look into X" no longer
    starts a session. The guard is deliberately narrow: it blocks a subagent from
    *owning* a session (choosing the mode, creating the directory, writing the session
    files or the index), because those are the points where the user has to be asked
    about an overlapping subject or an unresolvable root. Dispatching `Explore` agents
    for breadth *inside* an invoked session stays encouraged.
  - De-personalised (the source named its author throughout), and the "don't touch
    git" rule now also notes a notebook need not be a repository at all.
- **`explain-skill`** skill — explains one or more named skills or plugins as a
  single **one-page artifact**: invocation badges (who may call it, where it was
  found on disk), a when-to-use/when-not routing note, an options table built only
  from forms the source file documents, an inline-SVG behaviour flow with the
  **gates drawn distinctly** from automatic steps, and a worked example pair. Where
  the explained skill's own output is an artifact, that output is **embedded as a
  captioned facsimile** — scoped markup in a framed container, never a nested
  document or an `iframe` the CSP would blank. Resolution is by disk lookup with
  provenance recorded (project → personal → plugin cache → marketplace checkout);
  a harness-supplied skill with no file is labelled as described-from-listing with
  the unsubstantiated sections dropped. Accepts several targets; the header gains a
  sticky anchor **navigation bar only at two or more**. User-invoked only
  (`disable-model-invocation: true` plus a Step 0 subagent refusal), on the same
  reasoning as `show-me`: the page publishes under the user's account and the
  closing report is a conversation with them.
- `README.md` **Included skills** rows for `research` and `explain-skill`.

### Changed

- **`show-me`** — locked to user invocation. The skill sets
  `disable-model-invocation: true`, so the harness admits only a typed
  `/show-me`, and a **Step 0** refuses the run outright when it is reached from a
  subagent (including via a dispatched one). The reason is structural rather than
  stylistic: the skill's second half puts a decision to the user with
  `AskUserQuestion`, which a subagent has no channel for, and "the last thing
  posed" is only visible in the session where it was posed. The natural-language
  triggers came out of the description accordingly — prose like "show me that" no
  longer starts it.

## [1.1.0] — 2026-08-13

Six new skills, plus **output styles** as a second distributable asset class with
its own install path.

### Added

- **`nova-to-filament`** skill — audits a Laravel Nova app and all its customisation
  against a fixed taxonomy of Nova primitives, then emits a cpm-compliant migration
  spec under `docs/specifications/` (feeding `/cpm:epics`) mapping every primitive
  one-to-one onto a specified FilamentPHP version. Built from a reconciliation ledger
  with a hard gate; anything unmappable is flagged `needs-human` / `[rebuild]` rather
  than given a faked mapping. Plans the migration — it does not perform it.
- **`stakeholder-rewrite`** skill — rewrites a technical document into plain language
  for a non-technical audience (board, trustees, funders, service managers, the
  public) using ASD-STE100 Simplified Technical English as the discipline. Applies
  the STE rules that remove ambiguity, relaxes the maintenance-manual register a
  governance paper does not need, preserves every figure, date, and caveat exactly,
  and labels output "plain-language, STE-informed" unless genuine compliance was
  checked. Ships a non-redistributable-document guard for the ASD standard itself.
- **`operator-rewrite`** skill — the operational sibling of `stakeholder-rewrite`,
  for the people who *run* the thing: user guide, quick reference, runbook/SOP, or
  "what changes for you" note. Where the sibling strips detail, this one **protects**
  it — extracting an operational spine first and gating on "did every rule survive?"
  — and applies STE's procedural machinery in full. Reuses the sibling's ASD-STE100
  references by path rather than duplicating them.
- **Output styles as a second distributable asset class.** The repo now ships
  `.claude/output-styles/*.md` alongside `.claude/skills/`, with its own install
  path — Claude Code reads output styles only from `~/.claude/output-styles/` (or a
  project `.claude/output-styles/`) and `claude --add-dir` does **not** register
  them, so `./install.sh` is required for styles regardless of how skills were
  installed. Symlinked styles were verified to be honoured, so the installer
  symlinks rather than copies, keeping `git pull` as the whole update story.
  - **`Terse`** output style — answer-first, minimal prose: leads with the result,
    one line per file touched, no preamble or recap. Explicitly exempts code,
    commits, generated documents, and plan-mode plans from the brevity rule, and
    holds investigation and verification at full depth; fuller reasoning is
    available on request.
  - **`terse`** skill — toggles that style on or off by editing only the
    `outputStyle` key in the first settings file that already defines it
    (project `settings.local.json` → project `settings.json` → global), treating
    the built-in `default` as "off".
  - `install.sh` — second symlink loop over `.claude/output-styles/*.md` into
    `~/.claude/output-styles/`, with its own count line; skipped cleanly when the
    directory is absent.
  - `README.md` — **Included output styles** table, an **Output styles** install
    section, an **Adding an output style** contributor section, and a caveat on the
    `--add-dir` route noting it does not cover styles.
  - `CLAUDE.md` — sync rule extended to cover the output-styles table and the
    output-styles conventions.
- **`code-to-uml`** skill — maps how a subject (a comment, an order, a webhook, a
  job) moves through one or more repositories from the real code, then builds a
  **self-contained HTML artifact** of hand-authored SVG **UML activity and sequence
  diagrams** (plus optional system-context and data-model panels). Accuracy-first
  (every node/lifeline/message traces to verified `file:line`) and CSP-safe
  and hand-authored (inline SVG only — Mermaid renders natively in artifacts but is
  ruled out on layout control, and the CDN-based renderers are blocked by the CSP).
  Ships a `references/svg-uml-kit.md` drawing kit and an `assets/artifact-scaffold.html`
  theme-aware starter; defers to the `artifact-design` skill for visual calibration.
- **`show-me`** skill — explains the most recently posed question, position, or
  statement as a self-contained visual artifact: a fixed subject-resolution order
  (an unanswered gate → a stated position → pasted content → the user's own
  question), the confusion type mapped to a diagram form, and hand-authored inline
  SVG throughout. Its signature discipline is the **carry-back**: every fork the
  artifact names is re-presented in the session via `AskUserQuestion` with matching
  labels and meaning — no silently dropped options, and no manufactured decision
  where the artifact presents none. Grounds repo-related claims in real code and
  marks inferred nodes.
- `README.md` **Included skills** rows for `code-to-uml` and `show-me`.

### Changed

- **`code-to-uml`** — corrected the stated reason Mermaid is excluded. The Artifact
  runtime *does* render Mermaid natively, so the previous "the CSP blocks it, it
  renders nothing" claim was wrong; the exclusion now rests on layout control
  (auto-layout cannot express repo-coloured swimlanes, `inferred` nodes, exact
  fragment placement, or token-driven theming). The CSP claim still stands for
  PlantUML, kroki, and other CDN-based renderers.

## [1.0.0] — 2026-07-02

First tagged release: the shared Claude Code skill set, distributed by symlink
(`./install.sh`) or `claude --add-dir`, with runtime guardrails in `settings.json`.

### Skills shipped

- **`brief-to-mockups`** — turns a product brief (with functional requirements)
  into a single-file HTML showcase + locked style guide; routes surfaces to the
  bespoke or Filament lane at intake.
- **`mockup-to-blade`** — turns a mockup into production **bespoke** Blade/Livewire
  UI (fidelity = shared markup, verbatim classes).
- **`mockup-to-filament`** — turns a mockup into production **Filament** admin/CRUD
  UI (fidelity = shared theme, not markup; `fi-*` never hand-extracted).
- **`de-ai-copy`** — audits customer-facing text/graphics and strips
  obviously-AI-generated vocabulary and presentation.
- **`laravel-dtos`** — replaces data-clump argument lists with DTOs / value objects.
- **`solid-spec`** — surveys PHP/Laravel/JS for SOLID violations and writes a
  cpm-compliant refactor specification.
- **`markdown`** — HTML-safe markdown with correct hard line breaks; ships an
  optional `PostToolUse` reformatting hook.

### Added

- **Mockup skills substrate split**:
  - Split the former `mockup-fidelity` skill into destination-named build lanes —
    `mockup-to-blade` (bespoke) and the new `mockup-to-filament` (Filament) — each
    with a hard Step-0 refuse-to-run guard (asymmetric on a missing routing table:
    the bespoke lane asks/stops, the Filament lane proceeds).
  - Promoted the per-surface routing table to a **durable artifact** at
    `docs/mockups/surface-routing.md` (schema `surface · FRs · substrate · producer
    · builder`), written by `brief-to-mockups` and read by both builders' Step-0
    guards as their first act.
  - Added an identically-worded produce/consume **convention line** + sibling
    cross-refs to every family skill's description; scoped the "verbatim classes /
    never re-skin" rule to bespoke rows only in the managed `CLAUDE.md` block.
- **Check scripts** under `scripts/` covering the split's structural acceptance
  criteria (rename integrity, new-skill presence, convention line, README
  folder↔row correspondence, and a repo-wide dangling-reference sweep).
- **`CHANGELOG.md`** and a version marker in `README.md`.
- **`.gitignore`** rule for transient CPM session state (`docs/plans/.cpm-*`).

### Changed

- `README.md` **Included skills** table synced to the current skill set
  (`mockup-fidelity` row replaced by `mockup-to-blade`; `mockup-to-filament` added).

### Removed

- The `mockup-fidelity` skill (renamed to `mockup-to-blade`); no dangling by-name
  references remain on the live skill surface.

### Notes

- The cross-repo counterpart (the published `filament-mockup` skill in the
  `claude-code-marketplace` repo, spec requirements M8/M9) is delivered separately
  via that repo's own PR + plugin reinstall — it is not part of this repo's release.
