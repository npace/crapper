"""GDScript (Godot 4) functions and cyclomatic complexity.

Entries are `func`, `static func`, and `_init`, at top level or in an inner
`class`: the same functions dryer compares. A lambda stays inside the
function that contains it. A property `set` / `get` accessor and a lambda
bound to a top-level `var` are not entries, as in dryer.

Decision points: `if`, `elif`, `while`, `for`, each `match` branch
(including `_`, as the other languages count `default`), each `when` guard,
the conditional expression `a if c else b`, and `and` / `or` / `&&` / `||`.

The namespace is the file path without `.gd`, dotted, plus each enclosing
inner class: `scripts/player.gd` gives `scripts.player`, and its inner
class `Stats` gives `scripts.player.Stats`.
"""

from crapper.languages.treesitter import (
    ancestor_names,
    complexity,
    descendants,
    end_line,
    node_text,
    parse,
    start_line,
    strip_root,
)
from crapper.model import Function

_FUNCTIONS = {"function_definition", "constructor_definition"}
_NEST = _FUNCTIONS | {"lambda"}

_DECISIONS = {
    "if_statement",
    "elif_clause",
    "while_statement",
    "for_statement",
    "pattern_section",
    "pattern_guard",
    "conditional_expression",
}

_LOGIC = {"and", "or", "&&", "||"}


def _is_decision(node) -> bool:
    if node.type in _DECISIONS:
        return True
    return node.type == "binary_operator" and any(
        child.type in _LOGIC for child in node.children
    )


def _skip(node) -> bool:
    return node.type == "class_definition"


def _nested(node) -> bool:
    current = node.parent
    while current is not None:
        if current.type in _NEST:
            return True
        current = current.parent
    return False


def _file_namespace(path: str, source_root: str | None) -> str:
    relative = strip_root(path.replace("\\", "/"), source_root)
    if relative.endswith(".gd"):
        relative = relative[: -len(".gd")]
    return relative.replace("/", ".")


def _name(data: bytes, node) -> str:
    if node.type == "constructor_definition":
        return "_init"
    return node_text(data, node.child_by_field_name("name"))


def functions_in_source(
    source: str, path: str, source_root: str | None = None
) -> list[Function]:
    data, tree = parse(source, "gdscript")
    module = _file_namespace(path, source_root)
    found: list[Function] = []
    for node in descendants(tree.root_node):
        if node.type not in _FUNCTIONS or _nested(node):
            continue
        classes = ancestor_names(data, node, "class_definition", "name")
        found.append(
            Function(
                name=_name(data, node),
                namespace=".".join([module, *classes]),
                complexity=complexity(node, _is_decision, _skip),
                start_line=start_line(node),
                end_line=end_line(node),
                path=path,
                language="gdscript",
                start_byte=node.start_byte,
                end_byte=node.end_byte,
            )
        )
    return found
