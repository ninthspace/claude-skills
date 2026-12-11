---
name: herd-worktree
description: Make a working copy of a Laravel app served by Laravel Herd, with its own directory, branch, URL, HTTPS certificate, databases and cache, Redis, Horizon and session names, so two copies of one app can run side by side; list the copies; and remove a copy and everything it made once its work is merged back. Use when asked for a worktree of a Laravel or Herd app, a parallel copy of an app, or the status or removal of such a copy.
---

# herd-worktree

A copy is a `git clone` of the app beside it, at `{source dir}-{slug}`, on a
branch named `{slug}`, served by Herd at its own `.test` URL, with its own
databases and cache, Redis, Horizon and session names. The copy is made from
the source's current branch, and its work is merged back into that branch.

All the work is done by one script. Run it from the source app's directory
(or pass `--source {source dir}`) as:

```
/usr/bin/python3 {skill base directory}/scripts/herd_worktree.py
```

`{skill base directory}` is this skill's directory. The script needs Python
3.9 or later and the standard library only. Its subcommands are `plan`,
`create`, `status` and `destroy`.

## The Herd check

Any `herd` command starts Herd's app when it is stopped, and Herd's nginx
then takes port 443. Before a step that runs `herd` (`create`, merge-back's
`herd composer` and `herd php`, and `destroy --confirm`), check whether Herd
runs without starting it:

```
pgrep -x Herd
```

Exit 0 means Herd runs. Exit 1 means it is stopped: tell the user that the
`herd` commands of the next step will start Herd, and ask whether to go on.
Wait for the answer.

## Creating a copy

Take these steps in this order, every time. Ask each question in this run,
even when an earlier run in the conversation answered it: an answer given for
one copy is never reused for another.

1. **Ask one question:** "What is the work in this copy? One line." The
   answer is the description; the slug, branch, directory, URL and
   `APP_NAME` are derived from it.
2. **Plan.** Run:

   ```
   /usr/bin/python3 {skill base directory}/scripts/herd_worktree.py plan --description "{description}"
   ```

   Show the user its output. If it ends with `create would refuse`, stop:
   show the blocking conflicts it lists and what each needs, and make no
   copy.
3. **Large databases.** When `Databases to clone` lists a database of 1 GiB or
   more, or the clones together would use more than half of the free space
   it shows, offer to clone that database's schema without its data. Each
   database the user accepts is passed as `--schema-only {db}`.
4. **Other files.** Ask which other untracked files or directories to copy
   into the copy. Name `storage/app`, `auth.json` and any `.env.*` files
   other than `.env` and `.env.testing` (the script copies those two) that
   the source holds. Each path the user picks is passed as `--copy {path}`.
5. **Confirm.** Show the plan's site, directory, branch and databases, with
   the `--schema-only` and `--copy` choices, and ask: "Create this copy?"
   Go on only when the user says yes.
6. **The Herd check** (above).
7. **Create.** Run it in the background, since it clones databases and
   installs dependencies:

   ```
   /usr/bin/python3 {skill base directory}/scripts/herd_worktree.py create --description "{description}" --schema-only {db} --copy {path}
   ```

   Leave out the `--schema-only` and `--copy` options the user did not pick,
   and repeat each once per database or path. When it finishes, show the
   copy's URL and directory from its output.
8. **If create fails,** its output names the step it stopped at and lists
   each part it had made in a `created:` line. Show the user those lines, and
   offer to remove them with the destroy steps below; that copy's slug is the
   one `plan` showed.

## Listing the copies

```
/usr/bin/python3 {skill base directory}/scripts/herd_worktree.py status
```

For each copy it prints the slug, directory, URL, branch, the branch it was
cloned from, how many commits are not yet merged back, whether its tree is
clean, and whether each of its databases is present.

## Merging a copy's work back

Give these as steps the user confirms one at a time; ask before each and
wait for the answer.

1. **Commit in the copy.** In the copy's directory, commit the work on its
   `{slug}` branch.
2. **Check the source.** In the source's directory, check that
   `git status --porcelain` prints nothing and that `git branch --show-current`
   prints the branch `status` shows as the copy's `cloned from:`, without its
   `origin/` prefix (`cloned from: origin/main` means `main`). If either check
   fails, stop and tell the user what to fix.
3. **Pull.** In the source's directory:

   ```
   git pull --no-ff ../{copy dir} {slug}
   ```

   `{copy dir}` is the copy's directory name, `{source dir}-{slug}`.
4. **The Herd check** (above).
5. **Dependencies and migrations.** List what the merge changed, in the
   source's directory:

   ```
   git diff --name-only ORIG_HEAD HEAD
   ```

   Run only the commands it calls for, in the source's directory, and skip
   this step when it calls for none:

   - `composer.json` or `composer.lock` changed: `herd composer install --no-interaction`
   - a file under `database/migrations/` changed: `herd php artisan migrate`
   - `package.json` or `package-lock.json` changed: `npm ci && npm run build`;
     otherwise, when a file under `resources/` changed and the source has a
     `package.json`: `npm run build`

The copy's rewritten tracked files (`phpunit.xml`, `solo.yml`) are marked
skip-worktree in the copy, so edits made to them there are not committed and
are not merged back. Make lasting changes to those files in the source.

## Removing a copy

1. **Choose the copy.** Run `status` (above) and ask the user which copy to
   remove; its slug is `{slug}`.
2. **The Herd check** (above).
3. **Dry run.** Run, and show the user the output, which lists every
   directory, database and Herd part it would remove, and every process
   running in the copy (shells, servers, watchers) that it would stop first,
   and removes nothing:

   ```
   /usr/bin/python3 {skill base directory}/scripts/herd_worktree.py destroy {slug}
   ```

   If it prints `destroy refused` with a reason that offers `--discard`
   (commits not merged back, stashed changes, or commits that cannot be
   counted), go to step 4. If it is refused for any other reason, show the
   reason and stop.
4. **Unmerged work.** When `status` shows the copy's `unmerged:` count above
   0, or step 3's refusal offered `--discard`, list from the copy's directory
   the commits on its branches, tags or HEAD that no branch or tag of the
   source holds (what `destroy` counts), and its stashed changes:

   ```
   git fetch -q --prune origin && git log --oneline --ignore-missing --all HEAD --not --remotes=origin $(git ls-remote --tags origin | cut -f1)
   git stash list
   ```

   Show them with the refusal's reason, and ask the user whether to discard
   them. If the user says no,
   stop, and offer the merge-back steps. If yes, run the dry run again with
   `--discard`, show its list, and add `--discard` to step 6:

   ```
   /usr/bin/python3 {skill base directory}/scripts/herd_worktree.py destroy {slug} --discard
   ```
5. **Ask before removing.** Ask: "Remove these parts of the copy? This
   cannot be undone." Wait for the answer, and go on only when the user says
   all is well.
6. **Remove.** Run, adding `--discard` only when step 4 decided so:

   ```
   /usr/bin/python3 {skill base directory}/scripts/herd_worktree.py destroy {slug} --confirm
   ```

   It stops the copy's processes (SIGTERM, then SIGKILL after 5 seconds)
   before it drops or removes anything. If it prints `destroy stopped`, show
   the message; running the same command again finishes what is left. If it
   refuses because it is running inside the copy, run it from the source.

## Tests

The script's tests run from the repository root with
`uvx pytest .claude/skills/herd-worktree/tests`.
