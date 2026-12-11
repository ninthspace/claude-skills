# User checks

**Source spec**: docs/specifications/02-spec-herd-worktree-skill.md  
**Date**: 2026-12-10  
**Status**: Complete  
**Blocked by**: Epic 02-04-epic-skill-conversation-and-readme

## End-to-end run on a real Herd app
**Story**: 1  
**Status**: Complete  
**Started**: cpm-next 0.27.0 (2026-12-11)  
**Probed**: no runtime claim — the check is the user's run on a real Herd app (2026-12-11)  
**Blocked by**: —  
**Satisfies**: FR15  
**Test run**: 3 (3 full, 0 targeted) — full (closing spec 02 after the check's fixes and the audits') — uvx pytest .claude/skills/herd-worktree/tests/: 809 passed, 0 failed in 110s — tree b0171f048ba494ac539476e5d94830874a8569b3  
**Audit**: pass (2026-12-11), 3 findings fixed  
**Amended**: merge-back and status added to the check; HTTPS app required (2026-12-10) — cited: docs/reviews/01-review-herd-worktree-skill.md

**Acceptance Criteria**:

- the user picks a Laravel app on Herd served over HTTPS, with a clean tree and a MySQL database, runs `/herd-worktree` with a short description and confirms the plan; opens the copy's URL over HTTPS and sees the app served from the copy (a record changed in the copy does not appear in the source); makes and commits a one-line change in the copy and sees `status` report one unmerged commit; follows the skill's merge-back steps and sees the change in the source; then runs the skill's `destroy` for that copy and reports that the directory, its databases and its Herd site are gone, and that the source app still loads at its own URL `[user]`
  - Found in the check (2026-12-11): `create` stopped at `herd isolate 84` on hlh-ratings — Herd wrote `# ISOLATED_PHP_VERSION=84` there (`8.5` for ankor, the form the 02-01 probe saw), and `herd isolate` accepts only `8.4`. Fixed in .claude/skills/herd-worktree/scripts/herd_state.py (`_dotted`); test .claude/skills/herd-worktree/tests/test_herd_state_version.py:18 — red: `AssertionError: herd isolate would be given a version it rejects` with the `_dotted` call removed; suite 806 passed
  - Found in the check (2026-12-11): a second `/herd-worktree` run in the same session reused the first run's `storage/app` answer and created the copy without asking, and SKILL.md had no step asking the user to confirm the plan. SKILL.md's create steps now say every question is asked again in each run, and a new step 5 asks "Create this copy?" before create (.claude/skills/herd-worktree/SKILL.md, Creating a copy) — red: n/a (instructions to the model; checked by the next run of this check)
  - Found in the check (2026-12-11): merge-back step 5 ran `composer install`, `migrate` and `npm ci && npm run build` whatever the merge changed (a README-only merge here). Step 5 now lists `git diff --name-only ORIG_HEAD HEAD` and runs only the commands those files call for (.claude/skills/herd-worktree/SKILL.md, Merging a copy's work back) — red: n/a (instructions to the model)
  - Evidence (user, 2026-12-11): on hlh-ratings (Herd, HTTPS, MySQL `ratings`) the user ran `/herd-worktree worktree walkthrough` and confirmed the plan; the copy served over HTTPS at `hlh-ratings-worktree-walkthrough.test` and a record changed there did not appear in the source; commit `fa3ab7d` in the copy showed `unmerged: 1`; merge-back made `3ae8ae4` on the source's `production` with the README lines, then `unmerged: 0`; destroy stopped 9 processes Herd's devtools helper had started in the copy and removed it — checked after: directory, Herd certificate/Nginx/link gone, `ratings_worktree_walkthrough` absent from `SHOW DATABASES`, `status` reports no copies, `https://hlh-ratings.test` still answers as before — red: n/a (a [user] check)

---
