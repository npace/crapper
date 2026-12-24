"""GDScript (Godot 4) files are found, split into functions, and scored."""

import pytest

from crapper.cli import run
from crapper.discover import is_test_file, iter_source_files, language_of
from crapper.languages.gdscript import functions_in_source
from crapper.runners import run_coverage


def _touch(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("func run():\n\tpass\n", encoding="utf-8")


def test_gd_files_are_gdscript():
    assert language_of("scripts/player.gd") == "gdscript"


def test_godot_test_scripts_are_tests():
    assert is_test_file("scripts/test_player.gd")
    assert is_test_file("tests/player_spec.gd")
    assert not is_test_file("scripts/player.gd")
    assert not is_test_file("scripts/test_player.gdshader")


def test_addons_and_the_editor_cache_are_skipped(tmp_path):
    for relative in (
        "scripts/player.gd",
        "scripts/test_player.gd",
        "tests/unit/player_test.gd",
        "addons/gut/gut.gd",
        ".godot/editor/cache.gd",
    ):
        _touch(tmp_path / relative)
    found = [path.relative_to(tmp_path.resolve()).as_posix() for path in iter_source_files([tmp_path])]
    assert found == ["scripts/player.gd"]


def _scores(source, path="scripts/player.gd"):
    return [
        (fn.namespace, fn.name, fn.complexity)
        for fn in functions_in_source(source, path, "/proj")
    ]


def _cc(body):
    """Complexity of one function whose body is `body` (tab-indented lines)."""

    source = "func f(x, y, xs):\n" + "".join(f"\t{line}\n" for line in body.splitlines())
    [(_namespace, _name, complexity)] = _scores(source)
    return complexity


def test_a_straight_function_is_one():
    assert _cc("return x") == 1


def test_if_elif_and_else():
    assert _cc("if x:\n\tpass") == 2
    assert _cc("if x:\n\tpass\nelif y:\n\tpass\nelif xs:\n\tpass\nelse:\n\tpass") == 4


def test_loops():
    assert _cc("while x:\n\tpass") == 2
    assert _cc("for i in xs:\n\tpass") == 2


def test_each_boolean_operator_is_a_decision():
    assert _cc("return x and y") == 2
    assert _cc("return x or y") == 2
    assert _cc("return x && y") == 2
    assert _cc("return x || y") == 2
    assert _cc("return x and y or xs && x || y") == 5


def test_not_and_comparisons_are_not_decisions():
    assert _cc("return not x") == 1
    assert _cc("return !x") == 1
    assert _cc("return x in xs") == 1
    assert _cc("return x > y") == 1


def test_conditional_expression():
    assert _cc("return x if y else 0") == 2


def test_nested_decisions_add_up():
    source = "while x:\n\tfor i in xs:\n\t\tif i and y:\n\t\t\treturn i"
    assert _cc(source) == 5


def test_each_match_branch_counts_like_a_switch_case():
    without_wildcard = "match x:\n\t1, 2:\n\t\tpass\n\t3:\n\t\tpass\n\t[4, ..]:\n\t\tpass"
    assert _cc(without_wildcard) == 4
    with_wildcard = without_wildcard + "\n\t_:\n\t\tpass"
    assert _cc(with_wildcard) == 5


def test_a_when_guard_is_a_decision():
    assert _cc("match x:\n\tvar n when n > 3:\n\t\tpass\n\t_:\n\t\tpass") == 4


def test_a_lambda_counts_toward_its_function():
    body = "var g = func(k): return k if k else 0\nif x:\n\treturn g.call(y)"
    assert _cc(body) == 3


def test_functions_constructors_and_inner_class_methods_are_entries():
    source = """\
extends Node
class_name Player
signal hit(amount)
@export var speed := 3.0
var hp: int:
\tset(value):
\t\tif value > 0:
\t\t\thp = value
var on_hit = func(n): return n if n else 0

func _init(start):
\tif start:
\t\thp = start

static func make():
\treturn 1

func move(delta):
\tvar step = func(d):
\t\tif d > 0:
\t\t\treturn d
\t\treturn 0
\treturn step.call(delta)

class Stats:
\textends RefCounted
\tfunc total(xs):
\t\tfor x in xs:
\t\t\tpass
\tclass Deep:
\t\tfunc d(): pass

func after_inner():
\tpass
"""
    assert _scores(source) == [
        ("scripts.player", "_init", 2),
        ("scripts.player", "make", 1),
        ("scripts.player", "move", 2),
        ("scripts.player.Stats", "total", 2),
        ("scripts.player.Stats.Deep", "d", 1),
        ("scripts.player", "after_inner", 1),
    ]


def test_an_inner_class_does_not_charge_the_enclosing_scope():
    source = "class Box:\n\tfunc open(x):\n\t\tif x:\n\t\t\tpass\n"
    assert _scores(source) == [("scripts.player.Box", "open", 2)]


def test_entries_record_lines_and_language():
    source = "extends Node\n\nfunc a():\n\tpass\n\nfunc b(x):\n\tif x:\n\t\treturn 1\n\treturn 0\n"
    found = functions_in_source(source, "game/main.gd", "/proj")
    assert [(fn.name, fn.start_line, fn.end_line, fn.language, fn.path) for fn in found] == [
        ("a", 3, 4, "gdscript", "game/main.gd"),
        ("b", 6, 9, "gdscript", "game/main.gd"),
    ]
    assert found[0].namespace == "game.main"


_CHOOSE = "func choose(x):\n\tif x:\n\t\treturn 1\n\treturn 0\n"


def _report(tmp_path, lcov):
    _write_file(tmp_path / "scripts" / "player.gd", _CHOOSE)
    _write_file(tmp_path / "target" / "coverage" / "gdscript" / "lcov.info", lcov)
    code = run(["--root", str(tmp_path), "--use-existing-coverage", "scripts"])
    assert code == 0
    return (tmp_path / ".metrics" / "crap.edn").read_text(encoding="utf-8")


def _write_file(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_lcov_line_hits_give_coverage_and_crap(tmp_path):
    text = _report(tmp_path, "SF:scripts/player.gd\nDA:1,1\nDA:2,4\nDA:3,0\nDA:4,4\nend_of_record\n")
    assert ':name "choose"' in text
    assert ":complexity 2" in text
    assert ":coverage 75.0" in text
    assert ":crap 2.0625" in text


def test_branch_records_win_over_line_hits(tmp_path):
    lcov = "SF:scripts/player.gd\nDA:1,1\nDA:2,1\nDA:3,1\nDA:4,1\nBRDA:2,0,0,1\nBRDA:2,0,1,0\nend_of_record\n"
    text = _report(tmp_path, lcov)
    assert ":coverage 50.0" in text
    assert ":crap 2.5" in text


def test_godot_res_paths_and_absolute_paths_match_by_suffix(tmp_path):
    for sf in ("res://scripts/player.gd", str(tmp_path / "scripts" / "player.gd")):
        text = _report(tmp_path, f"SF:{sf}\nDA:1,1\nDA:2,1\nDA:3,1\nDA:4,1\nend_of_record\n")
        assert ":coverage 100.0" in text, sf


def test_a_file_the_report_does_not_mention_scores_zero(tmp_path):
    text = _report(tmp_path, "SF:scripts/other.gd\nDA:1,1\nend_of_record\n")
    assert ":coverage 0.0" in text
    assert ":crap 6.0" in text


_REPORT = ("target", "coverage", "gdscript", "lcov.info")
_FULL = "SF:scripts/player.gd\nDA:1,1\nDA:2,1\nDA:3,1\nDA:4,1\nend_of_record\n"


def _game(tmp_path, makefile=True):
    script = tmp_path / "scripts" / "player.gd"
    _write_file(script, _CHOOSE)
    if makefile:
        _write_file(tmp_path / "Makefile", "coverage:\n\ttrue\n")
    return script


def test_a_default_run_runs_make_coverage_in_the_root(tmp_path, monkeypatch, capsys):
    script = _game(tmp_path)
    stale = tmp_path.joinpath(*_REPORT)
    _write_file(stale, "SF:old.gd\nend_of_record\n")
    calls = []

    def make(command, cwd):
        calls.append((command, cwd, stale.exists()))
        _write_file(stale, _FULL)
        return 0

    monkeypatch.setattr("crapper.runners.run_shell", make)
    assert run_coverage(tmp_path, [script], None) == 0
    assert calls == [(["make", "coverage"], tmp_path.resolve(), False)]
    assert capsys.readouterr().err == ""


def test_the_default_run_scores_the_report_make_wrote(tmp_path, monkeypatch):
    _game(tmp_path)

    def make(command, cwd):
        _write_file(cwd.joinpath(*_REPORT), _FULL)
        return 0

    monkeypatch.setattr("crapper.runners.run_shell", make)
    # conftest stubs the CLI's coverage run; make is faked, so the real one is safe.
    monkeypatch.setattr("crapper.cli.run_coverage", run_coverage)
    assert run(["--root", str(tmp_path), "scripts"]) == 0
    text = (tmp_path / ".metrics" / "crap.edn").read_text(encoding="utf-8")
    assert ":coverage 100.0" in text


def test_a_failed_make_coverage_warns(tmp_path, monkeypatch, capsys):
    script = _game(tmp_path)
    monkeypatch.setattr("crapper.runners.run_shell", lambda command, cwd: 2)
    run_coverage(tmp_path, [script], None)
    assert "GDScript coverage exited 2. GDScript coverage will score 0%." in capsys.readouterr().err


def test_no_makefile_skips_gdscript_coverage(tmp_path, monkeypatch, capsys):
    script = _game(tmp_path, makefile=False)
    monkeypatch.setattr("crapper.runners.run_shell", lambda command, cwd: pytest.fail("ran"))
    run_coverage(tmp_path, [script], None)
    assert "No Makefile; skipping GDScript coverage." in capsys.readouterr().err


def test_a_make_that_writes_no_report_warns(tmp_path, monkeypatch, capsys):
    script = _game(tmp_path)
    monkeypatch.setattr("crapper.runners.run_shell", lambda command, cwd: 0)
    run_coverage(tmp_path, [script], None)
    assert "make coverage wrote no target/coverage/gdscript/lcov.info" in capsys.readouterr().err


_NO_REPORT = "No GDScript coverage report under the root; GDScript coverage will score 0%."


def test_scoring_gdscript_with_no_gdscript_report_warns(tmp_path, capsys):
    _game(tmp_path)
    _write_file(tmp_path / "coverage" / "lcov.info", "SF:src/app.py\nDA:1,1\nend_of_record\n")
    assert run(["--root", str(tmp_path), "--use-existing-coverage", "scripts"]) == 0
    assert _NO_REPORT in capsys.readouterr().err


def test_a_gdscript_report_or_no_coverage_does_not_warn(tmp_path, capsys):
    _report(tmp_path, _FULL)
    assert _NO_REPORT not in capsys.readouterr().err
    assert run(["--root", str(tmp_path), "--no-coverage", "scripts"]) == 0
    assert _NO_REPORT not in capsys.readouterr().err


def test_no_gdscript_files_does_not_warn(tmp_path, capsys):
    _write_file(tmp_path / "src" / "app.py", "def run():\n    return 1\n")
    assert run(["--root", str(tmp_path), "--use-existing-coverage", "src"]) == 0
    assert _NO_REPORT not in capsys.readouterr().err
