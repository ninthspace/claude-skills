"""The script's only lookups of programs on PATH and of free disk space.

Every other module calls `system.which` and `system.disk_free`, so tests can
replace both.
"""

import shutil
from typing import Optional


def which(name: str) -> Optional[str]:
    """The path of program `name` on PATH, or None."""
    return shutil.which(name)


def disk_free(path: str) -> int:
    """Free bytes on the volume holding `path`."""
    return shutil.disk_usage(path).free
