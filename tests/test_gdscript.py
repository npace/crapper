"""GDScript (Godot 4) files are found, split into functions, and scored."""

from crapper.discover import is_test_file, iter_source_files, language_of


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
