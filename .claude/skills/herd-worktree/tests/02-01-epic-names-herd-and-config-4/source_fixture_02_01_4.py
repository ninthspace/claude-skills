"""Shared helpers for the Story 02-01 S4 tests: source directories in tmp_path.

Not a test module. Each source is a directory named `ankor` holding the files
a case needs (`.env`, `.env.testing`, `phpunit.xml`, `phpunit.xml.dist`).
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL_DIR = HERE.parents[1]
for _p in (SKILL_DIR / "scripts", SKILL_DIR / "tests", HERE):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import names  # noqa: E402
from fakes import FIXTURE_DB_URL, FIXTURE_PASSWORD  # noqa: E402

FIXTURES = HERE / "fixtures"
DESCRIPTION = "Invoice export"
# The password embedded in FIXTURE_DB_URL, checked on its own as well.
DB_URL_PASSWORD = "fixture-url-pw-5521"
SECRETS = (FIXTURE_PASSWORD, FIXTURE_DB_URL, DB_URL_PASSWORD)


def fixture_text(name):
    return (FIXTURES / name).read_bytes().decode("utf-8")


def write_source(tmp_path, files, name="ankor"):
    """A source directory `tmp_path/name` holding `files` (file name -> text)."""
    src = Path(tmp_path) / name
    src.mkdir(parents=True, exist_ok=True)
    for file_name, text in files.items():
        (src / file_name).write_bytes(text.encode("utf-8"))
    return src


def env_text(*lines):
    return "".join(line + "\n" for line in lines)


def phpunit_text(*tags):
    """A minimal phpunit.xml whose <php> block holds `tags` (one per line)."""
    body = "".join("        {}\n".format(tag) for tag in tags)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<phpunit bootstrap="vendor/autoload.php" colors="true">\n'
        "    <php>\n" + body + "    </php>\n"
        "</phpunit>\n"
    )


def derived_for(src, databases=("ankor",), app_name="Ankor", app_url="http://ankor.test"):
    """`names.derive` for DESCRIPTION over the source at `src`."""
    source = names.Source(
        path=str(src), app_name=app_name, app_url=app_url, databases=list(databases)
    )
    return names.derive(DESCRIPTION, source)
