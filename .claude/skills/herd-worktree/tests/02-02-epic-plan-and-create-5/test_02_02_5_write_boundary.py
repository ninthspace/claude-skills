"""Story 02-02 S5: the NFR4 write check over `create`.

Criterion:
- in every `create` test, a check of writes fails when anything outside the
  copy changed: the copy's parent gains only the copy's directory, and every
  file under the source keeps its contents and mtime; read-only commands may
  run with cwd the source; with control: a `create` that writes a marker
  file into the source directory fails the check `[integration]`

The check is boundary_02_02_5 (its docstring states the rule, the source's
`.git` included). Every `create` test of this story applies it: the
successful run below and each failure in test_02_02_5_failure_report. The
controls run the same fixture with one extra step appended to
`create.STEPS` that makes the forbidden change, and assert the check fails;
the permitted run shows read-only commands in the source and writes in the
copy pass it.

Interfaces: see report_fixture_02_02_5 and boundary_02_02_5.
"""

import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from boundary_02_02_5 import assert_within_copy, take_snapshot, violations  # noqa: E402
from report_fixture_02_02_5 import (  # noqa: E402
    arrange_all_parts,
    create_module,
    make_layout,
    run_create,
)

MARKER = "marker-02-02-5.txt"


def _layout(tmp_path, monkeypatch):
    lay = make_layout(tmp_path, monkeypatch)
    arrange_all_parts(lay)
    return lay


def _append(monkeypatch, step):
    create = create_module()
    monkeypatch.setattr(create, "STEPS", list(create.STEPS) + [("extra_02_02_5", step)])


def _run(lay, capsys):
    before = take_snapshot(lay)
    code, out, runner = run_create(lay, capsys)
    return code, out, violations(lay, before, runner.calls)


# --- create keeps to the copy -------------------------------------------------------


def test_successful_create_writes_only_inside_the_copy(tmp_path, monkeypatch, capsys):
    lay = _layout(tmp_path, monkeypatch)
    before = take_snapshot(lay)
    code, out, runner = run_create(lay, capsys)
    assert code == 0, out
    assert lay.copy.is_dir()
    assert_within_copy(lay, before, runner.calls)


def test_reads_in_the_source_and_writes_in_the_copy_pass(tmp_path, monkeypatch, capsys):
    lay = _layout(tmp_path, monkeypatch)
    src, copy = str(lay.src), str(lay.copy)

    def permitted(ctx):
        ctx.runner.run(["git", "--no-optional-locks", "status", "--porcelain"], cwd=src)
        ctx.runner.run(["git", "rev-parse", "HEAD"], cwd=src)
        with open(os.path.join(copy, MARKER), "w") as fh:
            fh.write("inside the copy\n")

    _append(monkeypatch, permitted)
    code, out, found = _run(lay, capsys)
    assert code == 0, out
    assert found == []


# --- controls: the forbidden change fails the check ---------------------------------


def test_control_marker_file_in_the_source_fails(tmp_path, monkeypatch, capsys):
    lay = _layout(tmp_path, monkeypatch)
    marker = lay.src / MARKER

    def writes_marker(ctx):
        marker.write_text("outside the copy\n")

    _append(monkeypatch, writes_marker)
    _, _, found = _run(lay, capsys)
    assert any(str(marker) in v for v in found), found


def test_control_mtime_of_a_source_file_fails(tmp_path, monkeypatch, capsys):
    lay = _layout(tmp_path, monkeypatch)
    target = lay.src / "artisan"

    def touches(ctx):
        st = os.stat(str(target))
        os.utime(str(target), ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))

    _append(monkeypatch, touches)
    _, _, found = _run(lay, capsys)
    assert any(str(target) in v for v in found), found


def test_control_write_in_the_source_git_dir_fails(tmp_path, monkeypatch, capsys):
    lay = _layout(tmp_path, monkeypatch)
    src = str(lay.src)

    def tags_source(ctx):
        ctx.runner.run(["git", "tag", "marker-02-02-5"], cwd=src)

    _append(monkeypatch, tags_source)
    _, _, found = _run(lay, capsys)
    tag = os.path.join(src, ".git", "refs", "tags", "marker-02-02-5")
    assert any(tag in v for v in found), found
    assert any("git" in v and "tag" in v and "outside the copy" in v for v in found), found


def test_control_new_sibling_in_the_parent_fails(tmp_path, monkeypatch, capsys):
    lay = _layout(tmp_path, monkeypatch)
    sibling = lay.copy.parent / (lay.copy.name + "-extra")

    def adds_sibling(ctx):
        sibling.mkdir()

    _append(monkeypatch, adds_sibling)
    _, _, found = _run(lay, capsys)
    assert any(str(sibling) in v for v in found), found


def test_control_write_command_with_cwd_the_source_fails(tmp_path, monkeypatch, capsys):
    lay = _layout(tmp_path, monkeypatch)
    src = str(lay.src)

    def installs_in_source(ctx):
        ctx.runner.run(["npm", "install"], cwd=src)

    _append(monkeypatch, installs_in_source)
    _, _, found = _run(lay, capsys)
    assert any("npm" in v for v in found), found


def test_control_write_to_a_source_database_fails(tmp_path, monkeypatch, capsys):
    lay = _layout(tmp_path, monkeypatch)
    copy = str(lay.copy)

    def drops_source_db(ctx):
        ctx.runner.run(["mysql", "--user=root", "-e", "DROP DATABASE `ankor`"], cwd=copy)

    _append(monkeypatch, drops_source_db)
    _, _, found = _run(lay, capsys)
    assert any("ankor" in v and "DROP" in v for v in found), found


# --- the helper's reuse by destroy (02-03 S3) -----------------------------------------


def test_removing_only_the_copy_passes(tmp_path, monkeypatch, capsys):
    lay = _layout(tmp_path, monkeypatch)
    code, out, _ = run_create(lay, capsys)
    assert code == 0, out
    before = take_snapshot(lay)
    shutil.rmtree(str(lay.copy))
    assert violations(lay, before) == []
    # Control: removing a file of the source as well fails it.
    (lay.src / "artisan").unlink()
    assert any(str(lay.src / "artisan") in v for v in violations(lay, before)), violations(lay, before)
