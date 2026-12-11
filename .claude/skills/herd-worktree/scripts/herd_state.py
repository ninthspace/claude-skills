"""Herd's state, read from its config files without starting Herd (FR2).

`load` reads `config.json`, `Sites/`, `Certificates/` and `Nginx/` under
Herd's valet config directory. Nothing here starts a process or runs `herd`.
"""

import json
import os
import re
from typing import List, Optional, Tuple

DEFAULT_CONFIG_DIR = os.path.expanduser(
    "~/Library/Application Support/Herd/config/valet"
)

_ISOLATED = re.compile(r"^#\s*ISOLATED_PHP_VERSION=(\S+)")


class HerdConfigMissing(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _real(path) -> str:
    return os.path.realpath(os.fspath(path))


class HerdState:
    def __init__(self, config_dir: str, tld: str, parked_paths: Tuple[str, ...]):
        self.config_dir = config_dir
        self.tld = tld
        self.parked_paths = parked_paths

    @property
    def sites_dir(self) -> str:
        return os.path.join(self.config_dir, "Sites")

    def _site_file(self, folder: str, site: str, suffix: str = "") -> str:
        return os.path.join(self.config_dir, folder, f"{site}.{self.tld}{suffix}")

    def is_parked(self, directory: str) -> bool:
        """True when `directory`'s parent, after realpath, is a parked path.

        The directory need not exist yet.
        """
        return os.path.dirname(_real(directory)) in self.parked_paths

    def _links(self) -> List[str]:
        try:
            names = sorted(os.listdir(self.sites_dir))
        except OSError:
            return []
        return [n for n in names if os.path.islink(os.path.join(self.sites_dir, n))]

    def source_site(self, source_dir: str) -> Optional[str]:
        """The `Sites/` link resolving to `source_dir`, else its directory
        name when its parent is parked, else None."""
        target = _real(source_dir)
        for name in self._links():
            if _real(os.path.join(self.sites_dir, name)) == target:
                return name
        if self.is_parked(target):
            return os.path.basename(target)
        return None

    def is_linked(self, site: str) -> bool:
        # A broken link still counts: Herd still lists it and `herd unlink` removes it.
        return os.path.islink(os.path.join(self.sites_dir, site))

    def is_secured(self, site: str) -> bool:
        return os.path.isfile(self._site_file("Certificates", site, ".crt"))

    def isolated_version(self, site: str) -> Optional[str]:
        try:
            with open(self._site_file("Nginx", site), encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    match = _ISOLATED.match(line.strip())
                    if match:
                        return _dotted(match.group(1))
        except OSError:
            return None
        return None


def _dotted(version: str) -> str:
    """Herd writes the version as `8.5` or as `84`; `herd isolate` takes only `8.4`."""
    if re.fullmatch(r"\d{2,}", version):
        return f"{version[0]}.{version[1:]}"
    return version


def load(herd_config_dir=DEFAULT_CONFIG_DIR) -> HerdState:
    """Read Herd's state from `herd_config_dir` (a str or path)."""
    config_dir = os.fspath(herd_config_dir)
    config_path = os.path.join(config_dir, "config.json")
    try:
        with open(config_path, encoding="utf-8") as fh:
            config = json.load(fh)
    except OSError:
        raise HerdConfigMissing(f"Herd's config file {config_path} cannot be read")
    except ValueError:
        raise HerdConfigMissing(f"Herd's config file {config_path} is not valid JSON")
    if not isinstance(config, dict) or not isinstance(config.get("tld"), str):
        raise HerdConfigMissing(f"Herd's config file {config_path} has no tld")

    parked: List[str] = []
    paths = config.get("paths")
    for entry in paths if isinstance(paths, list) else []:
        if isinstance(entry, str) and entry.strip():
            real = _real(entry.rstrip("/") or "/")
            if real not in parked:
                parked.append(real)
    return HerdState(config_dir, config["tld"], tuple(parked))
