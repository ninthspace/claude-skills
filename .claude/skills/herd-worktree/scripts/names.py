"""Names a copy derives from one description of the work (FR1)."""

import os
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Dict, List

MAX_LABEL = 63
MAX_DATABASE = 64
# Laravel's parallel testing appends `_test_NN` to each database name.
PARALLEL_SUFFIX = 8

_HOST_LABEL = re.compile(r"^[A-Za-z0-9-]+$")


class NameRefused(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


@dataclass
class Source:
    path: str
    app_name: str
    app_url: str
    databases: List[str] = field(default_factory=list)
    tld: str = "test"


@dataclass
class Derived:
    slug: str
    copy_dir: str
    site: str
    branch: str
    app_name: str
    url: str
    databases: Dict[str, str]

    @property
    def slug_underscored(self) -> str:
        return underscored(self.slug)


def slugify(description: str) -> str:
    folded = unicodedata.normalize("NFKD", description)
    ascii_text = folded.encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", "-", ascii_text).strip("-")


def underscored(slug: str) -> str:
    return slug.replace("-", "_")


def derive(description: str, source: Source) -> Derived:
    slug = slugify(description)
    if not slug:
        raise NameRefused(
            "the description has no ASCII letters or digits, so it gives no slug"
        )

    parent, dir_name = os.path.split(source.path.rstrip("/"))
    copy_name = f"{dir_name}-{slug}"
    if len(copy_name) > MAX_LABEL:
        raise NameRefused(
            f"the copy's directory name {copy_name!r} is {len(copy_name)} characters; "
            f"a host label allows at most {MAX_LABEL}"
        )
    if not _HOST_LABEL.match(copy_name):
        raise NameRefused(
            f"the copy's directory name {copy_name!r} is not a valid host label "
            "(letters, digits and hyphens only)"
        )

    suffix = underscored(slug)
    databases: Dict[str, str] = {}
    for db in source.databases:
        if db in databases:
            continue
        derived = f"{db}_{suffix}"
        if len(derived) + PARALLEL_SUFFIX > MAX_DATABASE:
            raise NameRefused(
                f"the derived database name {derived!r} is {len(derived)} characters; "
                f"with the {PARALLEL_SUFFIX} characters parallel testing appends it "
                f"would exceed MySQL's {MAX_DATABASE}"
            )
        databases[db] = derived

    scheme = source.app_url.split("://", 1)[0] if "://" in source.app_url else "http"
    return Derived(
        slug=slug,
        copy_dir=os.path.join(parent, copy_name),
        site=copy_name,
        branch=slug,
        app_name=f"{source.app_name} {slug}",
        url=f"{scheme}://{copy_name}.{source.tld}",
        databases=databases,
    )
