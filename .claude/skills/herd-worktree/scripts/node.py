"""The Node version an `.nvmrc` selects among nvm's installed versions (FR21)."""

import os
import re
from typing import List, Optional, Tuple


def _installed(nvm_dir: str) -> List[Tuple[Tuple[int, ...], str]]:
    base = os.path.join(nvm_dir, "versions", "node")
    try:
        names = os.listdir(base)
    except OSError:
        return []
    found = []
    for name in names:
        match = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)", name)
        if match and os.path.isdir(os.path.join(base, name)):
            found.append((tuple(int(p) for p in match.groups()), name))
    return sorted(found)


def _alias(nvm_dir: str, value: str, depth: int = 0) -> str:
    """`value` with nvm aliases (`lts/*`, `default`, names under alias/) followed."""
    path = os.path.join(nvm_dir, "alias", value)
    if depth < 5 and os.path.isfile(path):
        with open(path, encoding="utf-8", errors="replace") as fh:
            target = fh.read().strip()
        if target and target != value:
            return _alias(nvm_dir, target, depth + 1)
    return value


def match(nvm_dir: str, nvmrc_value: str) -> Optional[str]:
    """The highest installed version (`v24.22.2`) matching the `.nvmrc` value, or None."""
    value = _alias(nvm_dir, nvmrc_value.strip())
    installed = _installed(nvm_dir)
    if value in ("node", "stable"):
        # nvm's built-in names for the newest installed version.
        return installed[-1][1] if installed else None
    numbers = re.fullmatch(r"v?(\d+)(?:\.(\d+))?(?:\.(\d+))?", value)
    if not numbers:
        return None
    wanted = tuple(int(p) for p in numbers.groups() if p is not None)
    matching = [name for version, name in installed if version[: len(wanted)] == wanted]
    return matching[-1] if matching else None


def bin_dir(nvm_dir: str, version: str) -> str:
    return os.path.join(nvm_dir, "versions", "node", version, "bin")
