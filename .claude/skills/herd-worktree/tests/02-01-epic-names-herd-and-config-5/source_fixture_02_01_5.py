"""Shared helpers for the Story 02-01 S5 tests: a source's config/ in tmp_path.

Not a test module. The fixtures are byte copies of ankor's `config/cache.php`,
`config/database.php`, `config/horizon.php` and `config/session.php`, never
edited; a case that needs a changed value edits the text after reading it.
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL_DIR = HERE.parents[1]
for _p in (SKILL_DIR / "scripts", SKILL_DIR / "tests", HERE):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

FIXTURES = HERE / "fixtures"
CONFIG_FILES = ("cache.php", "database.php", "horizon.php", "session.php")

# ankor's lines, as the story's Probed line records them.
CACHE_PREFIX_LINE = 106
REDIS_PREFIX_LINE = 150
HORIZON_PREFIX_LINE = 57
SESSION_COOKIE_LINE = 130
CONNECTION_PREFIX_LINES = (38, 56, 76, 94, 109)

CACHE_PREFIX_ENV = (
    "    'prefix' => env('CACHE_PREFIX', "
    "Str::slug(env('APP_NAME', 'laravel'), '_').'_cache_'),\n"
)
REDIS_PREFIX_ENV = (
    "            'prefix' => env('REDIS_PREFIX', "
    "Str::slug(env('APP_NAME', 'laravel'), '_').'_database_'),\n"
)
HORIZON_PREFIX_ENV = (
    "    'prefix' => env(\n"
    "        'HORIZON_PREFIX',\n"
    "        Str::slug(env('APP_NAME', 'laravel'), '_').'_horizon:'\n"
    "    ),\n"
)
SESSION_COOKIE_ENV = (
    "    'cookie' => env(\n"
    "        'SESSION_COOKIE',\n"
    "        Str::slug(env('APP_NAME', 'laravel'), '_').'_session'\n"
    "    ),\n"
)


def ankor_config():
    """ankor's four config files: file name -> text."""
    return {
        name: (FIXTURES / ("02_01_5_ankor." + name)).read_bytes().decode("utf-8")
        for name in CONFIG_FILES
    }


def replaced(text, old, new):
    """`text` with the one occurrence of `old` replaced by `new`."""
    assert text.count(old) == 1, "fixture text to replace must occur exactly once"
    return text.replace(old, new)


def write_source(tmp_path, files, name="ankor"):
    """A source directory `tmp_path/name` whose config/ holds `files`."""
    src = Path(tmp_path) / name
    config_dir = src / "config"
    config_dir.mkdir(parents=True, exist_ok=True)
    for file_name, text in files.items():
        (config_dir / file_name).write_bytes(text.encode("utf-8"))
    return src


def as_tuples(findings):
    """Findings as a set of (file, line, key), the file as a POSIX path."""
    return {(Path(str(f.file)).as_posix(), int(f.line), f.key) for f in findings}
