"""GDScript (Godot 4) files are found, split into functions, and scored."""

from crapper.discover import is_test_file, iter_source_files, language_of
from crapper.languages.gdscript import functions_in_source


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
