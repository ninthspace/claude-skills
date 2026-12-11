# Discussion: Worktrees for Laravel and Herd

**Date**: 2026-12-10  
**Participants**: Jordan, Margot, Bella, Sable, Tomas  
**Status**: Concluded

## Context
Source: Planwise note `note/01m9g3x945zyepfbqp5dpmy5br`. Git worktrees assume no resource contention; a Laravel app on Herd has shared databases, hostnames and certificates. Wanted: a skill that copies the app directory to a new one, repoints `.env`, `.env.testing` and `phpunit.xml` at a new URL and cloned databases, registers the URL in Herd with an HTTPS certificate, and later merges back conventionally, runs migrations, and on user confirmation destroys the copy and its databases.

## Decisions

- lbox is out of scope; the target is plain Laravel on Herd — user.
- Copy is a `git clone` of the local repo plus copied untracked config; the clone's `origin` is the source, so merge-back is a normal merge — Margot, Bella, Tomas (Jordan favoured a whole-directory copy).
- Destroy is guarded and only drops databases listed in a manifest the skill wrote — Tomas.

- Ship a tested script (with fixture tests for config rewriting and destroy guards), not a prose-only skill; Herd and DB calls sit behind thin wrappers — user chose this over Jordan's prose-only v1 (Casey argued for the script).
- Databases: MySQL/MariaDB and SQLite only in v1 — Bella.
- Commands: `create <slug>`, `status`, `destroy <slug>`; merge-back stays a manual `git merge` plus `php artisan migrate` the skill prompts for — Jordan.
- Script language: Python, standard library only — Margot, accepted by user.
- Cache, Redis, Horizon and session-cookie names derive from `APP_NAME` in stock config (checked in `ankor/config/{cache,database,horizon}.php`), so setting `APP_NAME` per copy isolates them; the script flags configs that hardcode a prefix — Bella, checked.
- `create` asks the user for a short description or name of the work; the slug, the `APP_NAME` variant, the URL (`{app}-{slug}.test`) and database names (`{db}_{slug}`) are all derived from it — user.

- Scheduler/mail: no `MAIL_MAILER` rewrite; Herd's mail catcher already keeps mail local. The script starts no scheduler or worker — user, correcting Tomas.
- Untracked files: `create` always copies `.env*`, and asks which other files or directories to copy (e.g. `storage/app`, `auth.json`); nothing else is copied by default — user, correcting Bella. Dependencies are installed (`composer install`, `npm install`), `storage:link` run.
- `create` runs only from a stable, clean, committed source, so the database snapshot and git state agree; merge-back is `git merge` plus `php artisan migrate` on the source, with no migration-diff warning — user, correcting Margot.

- `create` refuses a dirty source tree — user.

## Open Questions

None.

## Positions Not Taken

- Whole-directory copy including `vendor/` — Jordan favoured it for build speed; lost to `git clone` plus install, which gives a real `origin` for merge-back.
- Prose-only skill for v1 — Jordan; lost to the tested script, which Casey argued for.
- Stored manifest (`.worktree.json`) for `destroy` — Tomas; replaced by strict names derived from the slug, which Margot argued for.
- `MAIL_MAILER=log` rewrite, migration-diff warning, copying `storage/app` by default — dropped on the user's corrections.
- Postgres support — deferred; Bella.

## Recommended Next Step

`/cpm-next:plan docs/discussions/02-discussion-laravel-worktrees-for-herd.md`
