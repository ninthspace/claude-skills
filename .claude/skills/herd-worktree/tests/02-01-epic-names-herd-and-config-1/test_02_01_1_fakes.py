"""Story 02-01 S1: tests/fakes.py FakeRunner.

Criteria:
- `tests/fakes.py` provides `FakeRunner`: it records argv, cwd and extra env per
  call; scripts results by argv prefix (longest match wins) with an unscripted
  call returning `Result(0, "", "")`; passes `git` and `cp` through to the real
  binaries; and fails the test when a `git` argv contains `-C` or any call has no
  cwd.
- `FakeRunner` fails the test when any recorded argv contains the fixture
  database password or a fixture `DB_URL` value, so NFR2 is checked in every test
  that uses it; with control: a call with `-p{password}` fails.

Interface these tests fix (the story leaves them open):
- `FakeRunner()` takes no required arguments and has the Runner methods
  `run(argv, cwd, env)` and `pipe(argv1, argv2, cwd, env)`.
- `fake.calls` is a list, one entry per call in order, each with `.argv` (the
  list passed), `.cwd` and `.env` (the extra env passed).
- `fake.script(prefix, result)` scripts `result` (a `runner.Result`) for every
  call whose argv starts with the list `prefix`, element by element.
- `fakes.FIXTURE_PASSWORD` and `fakes.FIXTURE_DB_URL` are the fixture database
  password and `DB_URL` value (non-empty str) that every FakeRunner checks for.
- "Fails the test" means the call raises `pytest.fail.Exception` (via
  `pytest.fail`), so code under test that catches `Exception` cannot hide it.
These tests start no process except through the git/cp pass-through, so they
also run under the conftest guard unmarked.
"""

import sys
from pathlib import Path

import pytest

SKILL_DIR = Path(__file__).resolve().parents[2]
for _p in (SKILL_DIR / "scripts", SKILL_DIR / "tests"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import fakes  # noqa: E402
from runner import Result  # noqa: E402

FAILS = pytest.fail.Exception


def fields(result):
    return result.returncode, result.stdout, result.stderr


# recording


def test_records_argv_cwd_and_env_per_call(tmp_path):
    fake = fakes.FakeRunner()
    fake.run(["herd", "link", "ankor-x"], cwd=str(tmp_path), env={})
    fake.run(["mysql", "-e", "SHOW DATABASES"], cwd="/work/src", env={"MYSQL_PWD": "pw-not-the-fixture"})
    assert len(fake.calls) == 2
    first, second = fake.calls
    assert list(first.argv) == ["herd", "link", "ankor-x"]
    assert str(first.cwd) == str(tmp_path)
    assert dict(first.env or {}) == {}
    assert list(second.argv) == ["mysql", "-e", "SHOW DATABASES"]
    assert str(second.cwd) == "/work/src"
    assert dict(second.env) == {"MYSQL_PWD": "pw-not-the-fixture"}


def test_unscripted_call_returns_empty_success():
    fake = fakes.FakeRunner()
    r = fake.run(["herd", "secure", "ankor-x"], cwd="/work/src", env={})
    assert fields(r) == (0, "", "")


# scripting


@pytest.mark.parametrize("longest_first", [True, False])
def test_longest_prefix_wins_whatever_the_order(longest_first):
    fake = fakes.FakeRunner()
    short = Result(0, "short", "")
    long_ = Result(1, "long", "boom")
    pairs = [(["mysql", "-e"], long_), (["mysql"], short)]
    if not longest_first:
        pairs.reverse()
    for prefix, result in pairs:
        fake.script(prefix, result)

    assert fields(fake.run(["mysql", "-e", "SHOW DATABASES"], cwd="/w", env={})) == (1, "long", "boom")
    assert fields(fake.run(["mysql", "ankor_x"], cwd="/w", env={})) == (0, "short", "")


def test_prefix_matches_whole_arguments_not_string_prefix():
    fake = fakes.FakeRunner()
    fake.script(["mysql"], Result(7, "mysql", ""))
    r = fake.run(["mysqldump", "ankor"], cwd="/w", env={})
    assert fields(r) == (0, "", "")


def test_scripted_full_argv_matches():
    fake = fakes.FakeRunner()
    fake.script(["herd", "isolate", "8.3"], Result(0, "isolated", ""))
    assert fields(fake.run(["herd", "isolate", "8.3"], cwd="/w", env={})) == (0, "isolated", "")
    assert fields(fake.run(["herd", "isolate", "8.4"], cwd="/w", env={})) == (0, "", "")


def test_pipe_unscripted_returns_empty_success():
    fake = fakes.FakeRunner()
    r = fake.pipe(["mysqldump", "ankor"], ["mysql", "ankor_x"], cwd="/w", env={})
    assert fields(r) == (0, "", "")


# git and cp pass-through


def test_git_passes_through_to_real_git(tmp_path):
    fake = fakes.FakeRunner()
    r = fake.run(["git", "init", "-q"], cwd=str(tmp_path), env={})
    assert r.returncode == 0
    assert (tmp_path / ".git").is_dir()
    r = fake.run(["git", "rev-parse", "--is-inside-work-tree"], cwd=str(tmp_path), env={})
    assert fields(r)[:2] == (0, "true\n")
    assert [list(c.argv)[:2] for c in fake.calls] == [["git", "init"], ["git", "rev-parse"]]


def test_git_failure_comes_back_from_real_git(tmp_path):
    fake = fakes.FakeRunner()
    assert fake.run(["git", "init", "-q"], cwd=str(tmp_path), env={}).returncode == 0
    # A fresh repository has no commit, so real git fails here.
    r = fake.run(["git", "rev-parse", "--verify", "HEAD"], cwd=str(tmp_path), env={})
    assert r.returncode != 0


def test_cp_passes_through_to_real_cp(tmp_path):
    (tmp_path / "a.txt").write_text("hello\n")
    fake = fakes.FakeRunner()
    r = fake.run(["cp", "-c", "-R", "-p", "a.txt", "b.txt"], cwd=str(tmp_path), env={})
    assert r.returncode == 0
    assert (tmp_path / "b.txt").read_text() == "hello\n"
    assert list(fake.calls[0].argv)[0] == "cp"


# guards on every call


def test_git_with_dash_C_fails_the_test(tmp_path):
    fake = fakes.FakeRunner()
    with pytest.raises(FAILS):
        fake.run(["git", "-C", str(tmp_path), "status"], cwd=str(tmp_path), env={})


@pytest.mark.parametrize("argv", [["git", "status"], ["herd", "link", "x"]])
def test_call_without_cwd_fails_the_test(argv):
    fake = fakes.FakeRunner()
    with pytest.raises(FAILS):
        fake.run(argv, cwd=None, env={})


def test_fixture_secrets_are_defined():
    assert isinstance(fakes.FIXTURE_PASSWORD, str) and fakes.FIXTURE_PASSWORD
    assert isinstance(fakes.FIXTURE_DB_URL, str) and fakes.FIXTURE_DB_URL


def test_control_password_in_dash_p_fails_the_test():
    fake = fakes.FakeRunner()
    with pytest.raises(FAILS):
        fake.run(["mysql", f"-p{fakes.FIXTURE_PASSWORD}", "ankor"], cwd="/w", env={})


@pytest.mark.parametrize(
    "argv_of",
    [
        lambda pw, url: ["mysql", "--password", pw, "ankor"],
        lambda pw, url: ["mysqldump", f"--password={pw}", "ankor"],
        lambda pw, url: ["mysql", url],
        lambda pw, url: ["php", "artisan", f"--url={url}"],
    ],
    ids=["password-arg", "password-embedded", "db-url-arg", "db-url-embedded"],
)
def test_secret_in_any_argv_fails_the_test(argv_of):
    fake = fakes.FakeRunner()
    with pytest.raises(FAILS):
        fake.run(argv_of(fakes.FIXTURE_PASSWORD, fakes.FIXTURE_DB_URL), cwd="/w", env={})


def test_secret_in_either_side_of_a_pipe_fails_the_test():
    fake = fakes.FakeRunner()
    with pytest.raises(FAILS):
        fake.pipe(["mysqldump", f"-p{fakes.FIXTURE_PASSWORD}", "ankor"], ["mysql", "ankor_x"], cwd="/w", env={})
    with pytest.raises(FAILS):
        fake.pipe(["mysqldump", "ankor"], ["mysql", f"-p{fakes.FIXTURE_PASSWORD}", "ankor_x"], cwd="/w", env={})


def test_password_in_child_env_is_allowed():
    fake = fakes.FakeRunner()
    r = fake.run(
        ["mysql", "--protocol=TCP", "-h", "127.0.0.1", "-u", "root", "ankor_x"],
        cwd="/w",
        env={"MYSQL_PWD": fakes.FIXTURE_PASSWORD},
    )
    assert fields(r) == (0, "", "")
    assert dict(fake.calls[0].env) == {"MYSQL_PWD": fakes.FIXTURE_PASSWORD}
