# herd-worktree

Makes a second working copy of a Laravel app that Laravel Herd serves, so two
pieces of work on one app can run side by side without sharing a database,
cache, queue or session. Lists the copies, and removes a copy and everything
it made once its work is merged back.

You use it by asking Claude, for example "make a worktree of this app for the
invoice export". `SKILL.md` drives the conversation; one Python script
(`scripts/herd_worktree.py`) does the work.

## What a copy gets

From one line describing the work ("Invoice export"), the script derives a
slug (`invoice-export`) and gives the copy:

| Part | Value for a source `ankor` |
|---|---|
| Directory | `../ankor-invoice-export`, a `git clone` of the source |
| Branch | `invoice-export`, tracking the source's current branch |
| URL | `http(s)://ankor-invoice-export.test`, with an HTTPS certificate when the source has one |
| `APP_NAME` | `{source APP_NAME} invoice-export` |
| MySQL databases | `ankor_invoice_export`, and one per other database the config names, cloned with `mysqldump` |
| SQLite databases | inside the copy, copied with SQLite's backup API |
| `CACHE_PREFIX`, `REDIS_PREFIX`, `HORIZON_PREFIX`, `SESSION_COOKIE` | `_invoice_export` appended, when set |
| PHP version | the source's Herd isolation, applied to the copy |
| `solo.yml` | its top-level `name:` set to the copy's directory name |

It then runs `herd composer install`, `herd php artisan storage:link`, and
`npm ci` or `npm install` and `npm run build` when the app has a
`package.json`, using the Node version in `.nvmrc`. It starts no queue worker,
scheduler, Horizon or dev server.

The rewritten tracked files (`phpunit.xml`, `solo.yml`) are marked
skip-worktree in the copy, and copied files (`.env`, `.env.testing`) are
excluded, so the copy's `git status` stays clean and its commits hold only
the work.

## The four steps

| Step | What it does |
|---|---|
| `plan` | Shows the names, the config keys it will rewrite, each database with its size, the free disk space and every conflict that would stop `create`. Changes nothing. |
| `create` | Makes the copy. Refuses on any conflict `plan` reports. If a step fails, it lists the parts it had made so `destroy` can remove them. |
| `status` | Lists the copies of the source: URL, branch, commits not yet merged back, whether the tree is clean, and whether each database is present. |
| `destroy` | Without `--confirm`, lists what it would remove. With it, stops the copy's processes, then drops its databases, removes its Herd isolation, certificate and link, and deletes its directory. Refuses while work is unmerged unless `--discard` is given. |

Merging back is a `git pull --no-ff` of the copy's branch into the source,
which the skill walks through step by step, followed by only the installs and
migrations the merged files call for.

## Safety

- `plan` and the dry run of `destroy` change nothing.
- `create` writes only inside the copy's directory and the copy's new
  databases. It never writes to the source, apart from the read marks SQLite
  keeps in a `-shm` file beside a database the source app holds open.
- `create` refuses a source with uncommitted changes, a detached HEAD or a
  config it cannot rewrite safely: a `DB_URL`, a database name it cannot find,
  or values that hold `${…}`.
- Any `herd` command starts Herd if it is stopped. The skill checks with
  `pgrep -x Herd` first and asks before running one.
- Database passwords reach `mysql` only through the `MYSQL_PWD` environment
  variable, and no step prints them.

## Requirements

- macOS with Laravel Herd; the app served by Herd under its `.test` TLD.
- `herd`, `git`, `mysql`, `mysqldump` and `npm` on `PATH`.
- `/usr/bin/python3` (3.9 or later); the script uses the standard library only.
- A source app that is a git repository with an `artisan` file and a `.env`.

## Tests

From the repository root:

```
uvx pytest .claude/skills/herd-worktree/tests
```

The tests run no real `herd`, `mysql` or `npm`: a fake runner records each
command, and only `git` and `cp` run for real, in temporary directories.
