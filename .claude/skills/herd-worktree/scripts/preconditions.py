"""Whether a source can be copied (FR4): a Laravel app, a git repository on a
branch, with nothing uncommitted but untracked root `.env*` files."""

import os
from typing import List


def _porcelain_blocks(line: str) -> bool:
    """True for a `git status --porcelain` line other than an untracked root `.env*` file."""
    if line.startswith("?? "):
        path = line[3:].strip('"')
        if "/" not in path and path.startswith(".env"):
            return False
    return True


def check(source_dir: str, runner) -> List[str]:
    """The reasons the source cannot be copied; empty when it can."""
    reasons = []
    for name, what in (("artisan", "a Laravel app"), (".env", "a configured Laravel app")):
        if not os.path.isfile(os.path.join(source_dir, name)):
            reasons.append(f"the source has no {name}, so it is not {what}")
    if not os.path.exists(os.path.join(source_dir, ".git")):
        reasons.append("the source is not the top of a git repository (no .git)")
        return reasons

    head = runner.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=source_dir)
    if head.returncode != 0:
        reasons.append("git cannot read the source's HEAD (a repository with no commit?)")
    elif head.stdout.strip() == "HEAD":
        reasons.append("the source has a detached HEAD; check out a branch first")

    status = runner.run(["git", "--no-optional-locks", "status", "--porcelain"], cwd=source_dir)
    if status.returncode != 0:
        reasons.append("git status failed in the source")
    else:
        dirty = [line for line in status.stdout.splitlines() if line and _porcelain_blocks(line)]
        if dirty:
            shown = ", ".join(line[3:] for line in dirty[:5])
            more = f" and {len(dirty) - 5} more" if len(dirty) > 5 else ""
            reasons.append(
                f"the source has uncommitted changes ({shown}{more}); commit or stash them first"
            )
    return reasons
