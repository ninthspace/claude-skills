# Skill conversation and README

**Source spec**: docs/specifications/02-spec-herd-worktree-skill.md  
**Date**: 2026-12-10  
**Status**: Complete  
**Blocked by**: Epic 02-02-epic-plan-and-create, Epic 02-03-epic-status-and-destroy

## SKILL.md conversation
**Story**: 1  
**Status**: Complete  
**Started**: cpm-next 0.27.0 (2026-12-11)  
**Probed**: the script's interpreter → `/usr/bin/python3 --version` printed `Python 3.9.6` (run in the session); `pgrep -x Herd` as the Herd check → exit 0 while Herd's app runs (run in the session; exit 1 means none found, per `man pgrep`); `herd composer` and `herd php` → `~/Library/Application Support/Herd/bin/` holds `composer` and `php`, the commands `herd` passes through (listed in the session, no `herd` command run, since it starts Herd); the script's options → `build_parser()` in .claude/skills/herd-worktree/scripts/herd_worktree.py:42-87: `plan`/`create` take `--description`, `create` takes `--copy PATH` and `--schema-only DB` (repeatable), `status`, `destroy {slug}` with `--confirm` and `--discard`, all take `--source` (read in the session) (2026-12-11)  
**Blocked by**: —  
**Satisfies**: FR15, FR18, FR19, FR12  
**Test run**: 4 (0 full, 4 targeted) — targeted — uvx pytest .claude/skills/herd-worktree/tests/ (the targeted set below, run as the directory): 791 passed, 0 failed in 113s — tree 76906a596ff6236467611ef13e121a610c6f163e — .claude/skills/herd-worktree/SKILL.md → .claude/skills/herd-worktree/tests/test_skill_md.py  
**Audit**: pass (2026-12-11), 4 findings fixed  
**Amended**: status, schema-only, discard and create-failure flows added; merge-back gains a clean-source check and dependency install; script location and interpreter named; argument check made a parsing test (2026-12-10) — cited: docs/reviews/01-review-herd-worktree-skill.md
**Amended**: merge-back runs Composer and Artisan as `herd composer` and `herd php` in the source (2026-12-10) — cited: the user (2026-12-10): on Herd, PHP and Composer run through `herd php` and `herd composer`, which use the directory's isolated PHP version  
**Signal**: instructions-contradict-code — SKILL.md's destroy steps stopped on the dry run's refusal for unmerged commits before the `--discard` step, and its merge-back compared the source's branch with `cloned from:`, which carries `origin/` (docs/epics/02-04-epic-skill-conversation-and-readme.md Story 1 criteria 2-3; audit 1)  
**Signal**: instance-not-rule — the Herd check was required before `create` and `destroy --confirm` but not before merge-back's `herd composer` and `herd php` (docs/epics/02-04-epic-skill-conversation-and-readme.md Story 1 criterion 2; audit 1) — recurs: docs/epics/02-03-epic-status-and-destroy.md:51 (a rule applied where cited, not everywhere it holds) — raised 2026-12-11  

**Acceptance Criteria**:

- `SKILL.md` has a `description:` that names its triggers (worktree for a Laravel/Herd app, parallel copy of an app, status or destroy of a copy) and runs the script as `/usr/bin/python3 {skill base directory}/scripts/herd_worktree.py`, giving these steps in this order for creating a copy: one question for the description; run `plan` and stop on any blocking conflict; when `plan` shows a database large enough to matter, offer `--schema-only` for it; ask which other files or directories to copy, naming `storage/app`, `auth.json` and other `.env.*` files; `pgrep -x Herd` and, when Herd is stopped, say the `herd` commands will start it and ask; run `create` in the background; on failure, show the parts `create` reported and offer `destroy` `[manual]`
  - Evidence (manual, 2026-12-11): read .claude/skills/herd-worktree/SKILL.md:2-3 (the `description:` names a worktree of a Laravel or Herd app, a parallel copy, and a copy's status or removal) and :14-21 (the script run as `/usr/bin/python3 {skill base directory}/scripts/herd_worktree.py`); the create steps at :43-78 come in the criterion's order: one question for the description (:43), `plan` and stop on `create would refuse` (:46-53), `--schema-only` offered for a database of 1 GB or more (:55-58), other files with `storage/app`, `auth.json` and other `.env.*` files named (:59-62), the Herd check with `pgrep -x Herd` (:63, :24-37), `create` in the background (:64-73), and on failure the `created:` parts shown and `destroy` offered (:74-78) — red: n/a (a manual check, no test proves it)
- `SKILL.md` gives merge-back as steps the user confirms one by one: commit in the copy; in the source, check the tree is clean and that its current branch is the copy's cloned branch (as `status` prints it), stopping if either fails; `git pull --no-ff ../{copy dir} {slug}`; `herd composer install --no-interaction` and `herd php artisan migrate` in the source, and `npm ci && npm run build` when `package.json` exists; and a note that rewritten tracked files (`phpunit.xml`, `solo.yml`) are marked skip-worktree in the copy, so edits to them there are not committed `[manual]`
  - Evidence (manual, 2026-12-11): read .claude/skills/herd-worktree/SKILL.md:89-124: merge-back is steps the user confirms one at a time (:91-92): commit in the copy (:94), in the source a clean tree (`git status --porcelain` prints nothing) and the current branch equal to `status`'s `cloned from:` without its `origin/` prefix, stopping if either fails (:96-100), `git pull --no-ff ../{copy dir} {slug}` (:101-107), the Herd check before the `herd` commands (:108), `herd composer install --no-interaction` and `herd php artisan migrate` with `npm ci && npm run build` when `package.json` exists (:109-120), and the skip-worktree note for `phpunit.xml` and `solo.yml` (:122-124) — red: n/a (a manual check, no test proves it)
- `SKILL.md` gives destroy as: run `status` to choose the copy; the Herd check again; the `destroy` dry run shown to the user; when `status` shows unmerged commits, list them with `git log` and ask before adding `--discard`; `destroy --confirm` only after the user says all is well `[manual]`
  - Evidence (manual, 2026-12-11): read .claude/skills/herd-worktree/SKILL.md:126-170: `status` to choose the copy (:128), the Herd check (:130), the `destroy` dry run shown (:131-141), unmerged commits (by `status`, or a dry-run refusal that offers `--discard`) listed with `git log`, with `git stash list`, and `--discard` added, with the dry run shown again with it, only when the user says yes (:142-159), and `destroy --confirm` (:163-170) only after the user says all is well (:160-162) — red: n/a (a manual check, no test proves it)
- every `destroy … --confirm` command in `SKILL.md` is immediately preceded by a step that asks the user and waits for the answer, checked by reading each occurrence found with `grep -n -- '--confirm'` `[manual]`
  - Evidence (manual, 2026-12-11): `grep -n -- '--confirm' .claude/skills/herd-worktree/SKILL.md` found :28 (prose naming `destroy --confirm` as a step that runs `herd`, not a command) and :166, the one `destroy … --confirm` command, whose step 6 (:163) follows step 5 (:160-162), which asks "Remove these parts of the copy? This cannot be undone." and waits for the answer — red: n/a (a manual check, no test proves it)
- every `herd_worktree.py` command line in `SKILL.md` parses: a test extracts each one, substitutes placeholders (`{slug}`, `{description}`, paths) with sample values, and passes it to the script's argument parser, failing on any unknown option or missing argument; with control: a command line with a misspelt option fails the test `[unit]`
  - Evidence: tests pass, .claude/skills/herd-worktree/tests/test_skill_md.py:64, .claude/skills/herd-worktree/tests/test_skill_md.py:71 (each `herd_worktree.py` line of .claude/skills/herd-worktree/SKILL.md, placeholders replaced, through `build_parser().parse_args`) — red: `AssertionError: /usr/bin/python3 {skill base directory}/scripts/herd_worktree.py create --description "{description}" --schema_only {db} --copy {path}` with mutation of .claude/skills/herd-worktree/SKILL.md:68: `--schema-only` misspelt `--schema_only`
  - Evidence: .claude/skills/herd-worktree/tests/test_skill_md.py:82 [control] — red: `AssertionError: /usr/bin/python3 {skill base directory}/scripts/herd_worktree.py create --description "{description}" --copi {path}` with mutation of .claude/skills/herd-worktree/tests/test_skill_md.py:57: `parse_known_args` in place of `parse_args`, which accepts an unknown option

### Write SKILL.md
**Task**: 1.1  
**Description**: The conversation, commands, failure handling, merge-back and destroy steps.  
**Status**: Complete

### SKILL.md command test
**Task**: 1.2  
**Description**: Parse every command line in `SKILL.md` with the real parser.  
**Status**: Complete

---

## README row and code review
**Story**: 2  
**Status**: Complete  
**Started**: cpm-next 0.27.0 (2026-12-11)  
**Probed**: no runtime claim: the story's criteria are a README row and a code review (2026-12-11)  
**Blocked by**: Story 1  
**Satisfies**: FR16  
**Test run**: 8 (1 full, 7 targeted) — full (the deferred full run, closing spec 02) — uvx pytest .claude/skills/herd-worktree/tests/: 803 passed, 0 failed in 103s — tree 8823403ff5e1ab55a18fc26e5d138f0f8e5fe77f  
**Audit**: pass (2026-12-11), 3 findings fixed  
**Amended**: row created in 02-01 S1, so this story re-derives it from the final description; code review before merge added from CLAUDE.md (2026-12-10) — cited: docs/reviews/01-review-herd-worktree-skill.md

**Acceptance Criteria**:

- the `README.md` row for `herd-worktree` has a summary condensed from the final `description:` that says the skill ships a Python script with a pytest suite, and every folder under `.claude/skills/` has exactly one row in the table and every row names an existing folder, checked by listing both `[manual]`
  - Evidence (manual, 2026-12-11): README.md's `herd-worktree` row summarises the final `description:` (a copy with its own directory, branch, URL, certificate, databases and cache, Redis, Horizon and session names; list; remove after merge-back) and says it ships a standard-library Python script with a pytest suite; `ls .claude/skills` (20 folders) and the table's skill links (20, the `terse` row linking its skill and its output style) compared sorted with `diff`: no difference — red: n/a (a manual check, no test proves it)
- the skill's `scripts/` are reviewed as code before merge, as `CLAUDE.md` requires for a skill that ships a script: `/code-review` is run on the skill's diff and each finding is fixed or recorded on this story with the reason it stands `[manual]`
  - Evidence (manual, 2026-12-11): `/code-review .claude/skills/herd-worktree` returned 8 findings; 7 fixed, each with a test and red below, and 1 recorded as standing: `--herd-bin` is parsed and read by no module — it stands because it existed for FR10's versioned `php{NN}` binaries, which the user's `herd php`/`herd composer` decision replaced, and removing or reworking it is part of the FR10 **Pivot deferred** in docs/epics/02-02-epic-plan-and-create.md for `/cpm-next:plan` — red: n/a (the review is a manual check)
  - Evidence: .claude/skills/herd-worktree/tests/test_destroy.py:353 (the process pattern found by real `pgrep`, with a space, tab or slash after the copy's path, and not for a longer directory name) — red: `AssertionError: ('…', CompletedProcess(…))` with mutation of .claude/skills/herd-worktree/scripts/destroy.py:274: the pattern's `[ \t]` back to `\s`
  - Evidence: .claude/skills/herd-worktree/tests/test_destroy.py:390 (a process whose working directory is in the copy refuses) — red: `AssertionError: Removing: …` with mutation of .claude/skills/herd-worktree/scripts/destroy.py:285: the lsof result ignored
  - Evidence: .claude/skills/herd-worktree/tests/test_destroy.py:403 [control] (lsof's own entry ignored) — red: `AssertionError: destroy did not proceed (exit 1)` with mutation of .claude/skills/herd-worktree/scripts/destroy.py:302: lsof's own working directory counted
  - Evidence: .claude/skills/herd-worktree/tests/test_destroy.py:414 (an edit to a tracked create file beyond its rewritten lines refuses) — red: `AssertionError: destroy removed a copy with an edit to phpunit.xml` with mutation of .claude/skills/herd-worktree/scripts/destroy.py:184: every create file skipped whatever its change
  - Evidence: .claude/skills/herd-worktree/tests/test_destroy.py:429 (a source tag outside every branch does not count as the copy's work) — red: `AssertionError: destroy did not proceed (exit 1)` with mutation of .claude/skills/herd-worktree/scripts/destroy.py:254: the source's tags not excluded
  - Evidence: .claude/skills/herd-worktree/tests/test_destroy.py:446 (a database two users reach on one server is dropped once) — red: `AssertionError: a database was dropped twice: […]` with mutation of .claude/skills/herd-worktree/scripts/destroy.py:350: no dedup by server
  - Evidence: .claude/skills/herd-worktree/tests/test_destroy.py:492 (a staged edit under create's unstaged rewrite of a tracked create file refuses) — red: `AssertionError: destroy removed a copy with a staged edit` with mutation of .claude/skills/herd-worktree/scripts/destroy.py:154: the diff taken against the index, not HEAD
  - Evidence: .claude/skills/herd-worktree/tests/test_destroy.py:514 (a source tag made after the clone, never fetched by the copy, does not break the count) — red: `AssertionError: destroy did not proceed (exit 1)` with mutation of .claude/skills/herd-worktree/scripts/destroy.py:254: `--ignore-missing` dropped
  - Evidence (manual, 2026-12-11): SKILL.md's unmerged-work listing excludes the source's tags as `destroy` does (.claude/skills/herd-worktree/SKILL.md:142-149; `git log --ignore-missing … $(git ls-remote --tags origin | cut -f1)` run in a scratch clone with an unknown hash: exit 0) — red: n/a (a manual check)
  - Evidence: .claude/skills/herd-worktree/tests/test_create.py:238 (`--copy` copies a symlink's target, not the link) — red: `AssertionError: the copy's uploads still links to the shared directory` with mutation of .claude/skills/herd-worktree/scripts/create.py:184: `--copy` without `follow`
  - Evidence: .claude/skills/herd-worktree/tests/test_destroy.py:472 (`status` fetches with `--prune`, as `destroy` does) — red: `AssertionError: status counted against a branch the source deleted` with mutation of .claude/skills/herd-worktree/scripts/copies.py:105: `fetch` without `--prune`
  - Evidence (manual, 2026-12-11): the SKILL.md threshold now reads 1 GiB, the unit `plan` prints (.claude/skills/herd-worktree/SKILL.md:55) — red: n/a (a wording fix)

### Row and review
**Task**: 2.1  
**Description**: README row update, sync check, code review.  
**Status**: Complete

---
