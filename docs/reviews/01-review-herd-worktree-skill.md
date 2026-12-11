# Review: herd-worktree — worktrees for Laravel apps on Herd — epics

**Date**: 2026-12-10  
**Source**: docs/epics/02-01-epic-names-herd-and-config.md, docs/epics/02-02-epic-plan-and-create.md, docs/epics/02-03-epic-status-and-destroy.md, docs/epics/02-04-epic-skill-conversation-and-readme.md  
**Reviewers**: Jordan, Margot, Casey  
**Findings**: 35 (9 critical, 23 warnings, 3 suggestions)

## Summary

Three reviewers (PM, Architect, Test Engineer) reported 140 raw items; after checking against the files and merging duplicates, 35 findings would change what is built or how it is checked. The largest group was test seams that could not work as written: the runner and fake were built after the stories that needed them, the fake did not pass `cp` through, the subprocess guard blocked the runner's own tests, the write-boundary check failed correct runs, and `git status` rewrites `.git/index`. The second group was destroy safety: `create` did not re-check conflicts and could remove a pre-existing directory, destroy after a partial `create` was unproven, and MySQL being unreachable or the copy directory missing was undefined. All of these were fixed in the epics. One finding reached back into FR5 of the spec; the user approved the amendment and it is made. Two over-build findings (FR21, FR22, `phpunit.xml` rewriting) were not acted on because the user decided them. No overlay rules exist in this repository.

## Findings

- **[Critical]** 🏗️ **Margot**: the fake runner and Runner were built in 02-02 S1, after 02-01 stories that assert on them  
  → 02-01 Story 1, Story 2: independent tests had no fake to write against
- **[Critical]** 🏗️ **Margot** / 🧪 **Casey**: a direct `subprocess` call bypasses the runner, so "zero runner calls" cannot catch a `discover` that shells out  
  → 02-01 Story 2, criterion 3: the control could not fail
- **[Critical]** 🏗️ **Margot** / 🧪 **Casey**: `cp -c` went through a fake that only passed `git` through, so nothing was copied  
  → 02-02 Story 2, criteria 1–3: integration assertions could not pass
- **[Critical]** 🏗️ **Margot** / 🧪 **Casey**: the conftest guard forbade the real `sh`, `cat` and `true` the Runner's own test needs  
  → 02-02 Story 1 (old), criterion 1: guard and test contradicted each other
- **[Critical]** 🏗️ **Margot** / 🧪 **Casey**: `git status` refreshes `.git/index`, so "every source file keeps its mtime" fails a correct `plan`  
  → 02-02 Story 1, criterion 4; Story 5, criterion 2
- **[Critical]** 🏗️ **Margot** / 🧪 **Casey**: the NFR4 check failed on any command cwd outside the copy, which a correct `create` needs  
  → 02-02 Story 5, criterion 2
- **[Critical]** 🧪 **Casey**: a failure at the Python-only `rewrite` step cannot be injected through the fake runner  
  → 02-02 Story 5, criterion 1
- **[Critical]** 📋 **Jordan** / 🏗️ **Margot** / 🧪 **Casey**: `create` did not re-check `plan`'s conflicts, and clone-failure cleanup could remove a directory that existed before the run  
  → 02-02 Story 2, criterion 4: user data loss
- **[Critical]** 🏗️ **Margot**: "cloned branch" was never defined, yet status, the unmerged guard and merge-back depend on it  
  → 02-03 Story 1, Story 2; 02-04 Story 1
- **[Warning]** 📋 **Jordan** / 🏗️ **Margot**: destroy after a partial `create` was unproven, and step order could orphan databases  
  → 02-02 Story 5; 02-03 Story 3
- **[Warning]** 🏗️ **Margot** / 🧪 **Casey**: 02-02 S2–S4 all edit `create` in parallel; 02-01 S4/S5 share `config.py`; 02-03 S1/S2 share copy discovery  
  → Blocked by lines
- **[Warning]** 🏗️ **Margot** / 📋 **Jordan** / 🧪 **Casey**: `{Herd bin}`, the disk check volume, `shutil.which` and nvm dir had no override or seam  
  → 02-01 Story 1; 02-02 Story 1
- **[Warning]** 🏗️ **Margot**: the CLI contract (arguments, source directory, `main` return) was scattered and unstated  
  → 02-01 Story 1; 02-04 Story 1, criterion 3
- **[Warning]** 🏗️ **Margot**: MySQL connection options were owned only by the `create` story, though plan, status and destroy connect too; NFR2 checked only for `create`  
  → 02-02 Story 1, Story 3
- **[Warning]** 📋 **Jordan** / 🏗️ **Margot** / 🧪 **Casey**: `plan` did not report FR4 preconditions, FR17, or the non-blocking reports  
  → 02-02 Story 1
- **[Warning]** 🧪 **Casey**: `plan` had no clean-fixture control and its log allow-list had no floor  
  → 02-02 Story 1, criteria 3–4
- **[Warning]** 🧪 **Casey** / 📋 **Jordan**: `pipe` had no large-producer case and no memory bound (user's global memory rule)  
  → 02-02 Story 1 (old), criterion 1
- **[Warning]** 🏗️ **Margot** / 📋 **Jordan** / 🧪 **Casey**: parked meant "under" rather than parent-equals; per-site link, certificate and isolation queries missing; `--herd-config-dir` unverifiable in S2  
  → 02-01 Story 2
- **[Warning]** 🧪 **Casey** / 🏗️ **Margot**: Python 3.9 compatibility untested while tests run on 3.12; `sys.stdlib_module_names` is 3.10+  
  → 02-01 Story 1, criterion 4
- **[Warning]** 📋 **Jordan** / 🏗️ **Margot** / 🧪 **Casey**: timing checked when the suite is tiny and mixed with the subprocess guard; S1 c1 mixed manual and test proofs  
  → 02-01 Story 1, criteria 1 and 5
- **[Warning]** 🧪 **Casey**: prefix suffix rule ambiguous for a trailing `_`  
  → 02-01 Story 4, criterion 2
- **[Warning]** 📋 **Jordan** / 🧪 **Casey** / 🏗️ **Margot**: `_DB_` substring rule flags `TELESCOPE_DB_CONNECTION`; no ankor control  
  → 02-01 Story 4, criterion 4
- **[Warning]** 📋 **Jordan**: Laravel loads `.env.testing` instead of `.env`, not on top of it; MySQL default `DB_DATABASE` is `laravel`  
  → spec FR5; 02-01 Story 4, criterion 1
- **[Warning]** 📋 **Jordan** / 🧪 **Casey** / 🏗️ **Margot**: a tracked `.env.testing` (or untracked `phpunit.xml`) is never rewritten, leaving the copy's tests on the source database  
  → spec FR5; 02-02 Story 2
- **[Warning]** 🧪 **Casey** / 🏗️ **Margot**: `cp -R` into the clone's existing `storage/app` nests it; `--copy` paths escaping the source unchecked; skip-worktree never exercised by ankor's `phpunit.xml`  
  → 02-02 Story 2, criteria 1–2
- **[Warning]** 🧪 **Casey**: no dedupe case; WAL fixture could pass vacuously; default SQLite path unnamed  
  → 02-02 Story 3
- **[Warning]** 📋 **Jordan** / 🧪 **Casey** / 🏗️ **Margot**: nvm alias resolution undefined; no numeric-sort fixture; `composer install` could prompt in a background run  
  → 02-02 Story 4
- **[Warning]** 🧪 **Casey** / 🏗️ **Margot**: `pgrep` exit codes and prefix matching; destroy fixture for the collision case ambiguous; tags `[unit]` on clone-based tests; MySQL unreachable and copy directory missing undefined; symlink deletion; Herd skip detection; NFR4 for destroy  
  → 02-03 Story 2, Story 3
- **[Warning]** 📋 **Jordan** / 🏗️ **Margot** / 🧪 **Casey**: SKILL.md lacked FR18's discard flow, `status`, `--schema-only`, create-failure handling, a clean-source check and dependency install at merge-back; `--help` cannot catch a misspelt option  
  → 02-04 Story 1
- **[Warning]** 📋 **Jordan** / 🏗️ **Margot**: CLAUDE.md requires code review for a skill shipping a script, and the README row must land in the same change as the skill folder  
  → 02-01 Story 1; 02-04 Story 2
- **[Warning]** 📋 **Jordan**: nothing usable until 02-04; real-machine unknowns surface only in 02-05  
  → epic order
- **[Warning]** 📋 **Jordan**: FR21 (nvm), FR22 (Solo) and `phpunit.xml` rewriting serve no shape the reference app ankor has  
  → 02-01 Story 4; 02-02 Story 2, Story 4
- **[Suggestion]** 📋 **Jordan** / 🧪 **Casey**: the user check skips merge-back and `status`, and does not require an HTTPS app  
  → 02-05 Story 1
- **[Suggestion]** 📋 **Jordan** / 🧪 **Casey** / 🏗️ **Margot**: non-ASCII descriptions, DNS-safe directory names, source not served by Herd, branch `{slug}` already in the source  
  → 02-01 Story 1; 02-02 Story 1
- **[Suggestion]** 🏗️ **Margot**: unparked-path link/unlink never tried on a real machine  
  → 02-05 Story 1

## Remediation

- Fixed: runner and fake built too late → Runner, `FakeRunner`, conftest guard and CLI contract moved into 02-01 S1
- Fixed: runner-call control cannot catch direct subprocess → 02-01 S2 control uses the conftest guard
- Fixed: `cp` not passed through → `FakeRunner` passes `git` and `cp` through (02-01 S1)
- Fixed: guard blocks runner tests → `@pytest.mark.real_processes` opt-out (02-01 S1)
- Fixed: `git status` rewrites `.git/index` → `git --no-optional-locks status` required (02-02 S1)
- Fixed: NFR4 check on cwd → check limited to writes, read-only commands allowed in the source (02-02 S5, 02-03 S3)
- Fixed: failure injection at Python steps → named `create.STEPS` replaced by `monkeypatch`, every step covered (02-02 S2, S5)
- Fixed: `create` without conflict re-check and clone cleanup → `check` step first; control that a pre-existing directory is untouched (02-02 S2)
- Fixed: cloned branch undefined → `git checkout -b {slug} --track origin/{branch}`; read as `{slug}@{upstream}` (02-02 S2, 02-03, 02-04)
- Fixed: destroy after partial create → step order puts config and `keep_clean` before databases; destroy-after-each-failure criterion (02-03 S3)
- Fixed: parallel stories sharing files → 02-02 S2→S3→S4 serialised; 02-01 S5 blocked by S4; 02-03 S2 blocked by S1 with shared `copies.find`
- Fixed: missing seams → `--herd-bin`, `--nvm-dir`, `--source`, `system.which`, `system.disk_free`, datadir volume (02-01 S1, 02-02 S1)
- Fixed: CLI contract → argparse contract and `main -> int` in 02-01 S1; SKILL.md commands parsed by the real parser (02-04 S1)
- Fixed: MySQL options ownership and NFR2 coverage → `mysql.client` in 02-02 S1; `FakeRunner` checks every argv for the password
- Fixed: `plan` output gaps → preconditions, FR17 and non-blocking reports in `plan`; clean control; log floor (02-02 S1)
- Fixed: `pipe` large producer and memory → 10 MB producer under timeout; 200 MB `tracemalloc` bound with control (02-01 S1)
- Fixed: Herd discovery → `HerdState` with parent-equals parked rule, `is_linked`, `is_secured`, `isolated_version` (02-01 S2)
- Fixed: Python 3.9 → `/usr/bin/python3` compile-and-help smoke test (02-01 S1)
- Fixed: timing and mixed proofs → timing in 02-03 S3 as `[manual]`; 02-01 S1 c1 is layout only
- Fixed: prefix suffix → ankor example and no-trailing-underscore case (02-01 S4)
- Fixed: `_DB_` rule → other non-empty `*_DATABASE` keys only, ankor control (02-01 S4); spec wording waits on the FR5 decision
- Fixed: `cp` semantics, `--copy` validation, `cp -c` fallback, skip-worktree fixture, set comparison with floor (02-02 S2)
- Fixed: dedupe, WAL control, default SQLite path (02-02 S3)
- Fixed: nvm aliases via `alias/` files, numeric sort fixture, `--no-interaction`, real dev-script control (02-02 S4)
- Fixed: destroy guards and removal details → `pgrep` pattern and exits, traversal slug, collision cases per rule, MySQL unreachable refuses, missing directory reports orphans, symlink safety, Herd skip detection, NFR4 for destroy (02-03 S2, S3)
- Fixed: SKILL.md flows → status, schema-only, discard, create failure, clean-source check, dependency install, script path and interpreter (02-04 S1)
- Fixed: CLAUDE.md conventions → README row in 02-01 S1; `/code-review` criterion in 02-04 S2
- Fixed: user check scope → HTTPS app, `status` and merge-back added (02-05 S1)
- Fixed: non-ASCII, DNS-safe names, no Herd site, existing branch → 02-01 S1, 02-02 S1
- Fixed: Laravel env loading, MySQL default database name, and tracked `.env.testing` / untracked `phpunit.xml` → the user approved amending spec FR5 (2026-12-10): `.env.testing` read alone, default `laravel`, all four files rewritten whether tracked or not; 02-01 S4 and 02-02 S2 updated
- Not acted on: nothing usable until 02-04 → an early real run would need a `[user]` criterion outside the final user-checks epic, which the plan rules forbid; 02-05 is the real run
- Not acted on: FR21, FR22 and `phpunit.xml` rewriting as over-build → the user asked for `.nvmrc` and `solo.yml` handling in this planning session, and `phpunit.xml` rewriting was decided in discussion 02
- Not acted on: unparked-path real check → no unparked location is in use on this machine; covered by fake-runner tests
