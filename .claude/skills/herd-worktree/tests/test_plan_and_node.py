"""Lead-written tests for plan and node beyond Story 02-02 S1's independent tests."""

import node


def _install(tmp_path, *versions):
    for version in versions:
        (tmp_path / "versions" / "node" / version / "bin").mkdir(parents=True)
    return str(tmp_path)


def test_node_and_stable_select_the_newest_installed(tmp_path):
    nvm_dir = _install(tmp_path, "v22.11.0", "v24.22.2", "v20.18.1")
    assert node.match(nvm_dir, "node") == "v24.22.2"
    assert node.match(nvm_dir, "stable") == "v24.22.2"


def test_node_with_nothing_installed_has_no_match(tmp_path):
    assert node.match(str(tmp_path), "node") is None


def test_major_version_selects_its_highest_install(tmp_path):
    """Control for the newest-installed names: `22` is not the newest."""
    nvm_dir = _install(tmp_path, "v22.1.0", "v22.11.0", "v24.22.2")
    assert node.match(nvm_dir, "22") == "v22.11.0"


def test_missing_source_database_is_reported_without_blocking(tmp_path, monkeypatch, capsys):
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent / "02-02-epic-plan-and-create-1"))
    import herd_worktree
    import system
    from plan_fixture_02_02_1 import MysqlServer, build_layout, isolate_git, plan_argv

    isolate_git(monkeypatch, tmp_path)
    layout = build_layout(tmp_path)
    monkeypatch.setattr(system, "which", lambda name: "/fixture/bin/" + name)
    monkeypatch.setattr(system, "disk_free", lambda path: layout.free)
    layout.databases.remove("ankor_testing")
    code = herd_worktree.main(plan_argv(layout), runner=MysqlServer(layout))
    out = capsys.readouterr().out
    assert code == 0, out
    assert "ankor_testing does not exist in MySQL" in out
