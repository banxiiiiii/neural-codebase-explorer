"""Bounded static facts over captured Python source, shared by optional analysis views."""

from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from tree_sitter import Parser

from app.exploration.symbols import Symbol, symbols
from app.ingestion.chunker import PYTHON

DEFINITIONS = {"function_definition", "class_definition"}
BRANCHES = {
    "if_statement",
    "elif_clause",
    "for_statement",
    "while_statement",
    "except_clause",
    "conditional_expression",
    "case_clause",
    "for_in_clause",
}


@dataclass
class Facts:
    symbol: Symbol
    kind: str = "unresolved"
    references: set[tuple[str, str]] = field(default_factory=set)
    shape: tuple[str, ...] = ()
    operations: set[str] = field(default_factory=set)
    parameters: int = 0
    branches: int = 0
    depth: int = 0
    calls: int = 0
    reductions: int = 0
    complete: bool = True

    @property
    def callable(self):
        return self.kind == "function_definition" and self.complete

    @property
    def metrics(self):
        parts = self.symbol.fragments
        return (
            parts[-1].end_line - parts[0].start_line + 1,
            self.parameters,
            self.branches,
            self.depth,
            self.calls,
        )


def is_sum_loop(node):
    """Recognize a zero initializer followed by a simple accumulator loop."""
    previous = node.prev_named_sibling
    block = node.child_by_field_name("body")
    target = node.child_by_field_name("left")
    if (
        previous is None
        or previous.type != "expression_statement"
        or previous.named_child_count != 1
        or block is None
        or block.named_child_count != 1
        or target is None
    ):
        return False
    statement = block.named_child(0)
    if statement.type != "expression_statement" or statement.named_child_count != 1:
        return False

    init = previous.named_child(0)
    update = statement.named_child(0)
    if init.type != "assignment" or update.type != "augmented_assignment":
        return False

    def text(node, field):
        part = node.child_by_field_name(field)
        return part.text if part is not None else None

    return (
        text(init, "right") == b"0"
        and text(init, "left") == text(update, "left")
        and text(update, "operator") == b"+="
        and text(update, "right") == target.text
    )


def inspect_body(facts, body):
    shape = []
    stack = [(body, 0)]
    while stack:
        node, depth = stack.pop()
        if node.type in DEFINITIONS or node.type == "comment":
            continue
        if (
            node.type == "expression_statement"
            and node.prev_named_sibling is None
            and node.named_child_count == 1
            and node.named_child(0).type == "string"
        ):
            continue
        if len(shape) >= 8192:
            facts.complete = False
            break
        if node.type in BRANCHES:
            if node.type == "for_statement" and is_sum_loop(node):
                facts.reductions += 1
            facts.branches += 1
            depth += 1
            facts.depth = max(facts.depth, depth)
        shape.append(node.type)
        operations = []
        if node.type == "pair":
            value = node.child_by_field_name("value")
            if (
                value
                and value.type in {"identifier", "attribute"}
                and value.end_byte - value.start_byte <= 256
            ):
                facts.references.add(("references", value.text.decode()))
        if node.type == "call":
            facts.calls += 1
            name = node.child_by_field_name("function")
            if (
                name
                and name.type in {"identifier", "attribute"}
                and name.end_byte - name.start_byte <= 256
            ):
                target = name.text.decode()
                facts.references.add(("calls", target))
                operations.append(target.rsplit(".", 1)[-1])
        if node.type in {
            "integer",
            "float",
            "true",
            "false",
            "none",
            "string_content",
            "format_specifier",
        }:
            operations.append("literal:" + node.text[:80].decode(errors="replace"))
        if node.type in {
            "binary_operator",
            "unary_operator",
            "not_operator",
            "comparison_operator",
            "augmented_assignment",
            "boolean_operator",
        }:
            for child in node.children:
                if not child.is_named:
                    operations.append(child.type)
        shape.extend(operations)
        facts.operations.update(operations)
        stack.extend((child, depth) for child in reversed(node.named_children))
    facts.shape = tuple(shape)


def module_name(path):
    return ".".join(PurePosixPath(path).with_suffix("").parts).removesuffix(".__init__")


def read_import(node, path):
    module = node.child_by_field_name("module_name")
    prefix = module.text.decode() if module else ""
    if prefix.startswith("."):
        levels = len(prefix) - len(prefix.lstrip("."))
        parents = PurePosixPath(path).parts[:-levels]
        prefix = ".".join((*parents, prefix.lstrip("."))).strip(".")
    for part in node.children_by_field_name("name"):
        alias = part.child_by_field_name("alias")
        name = (part.child_by_field_name("name") or part).text.decode()
        local = alias.text.decode() if alias else name.split(".")[0]
        target = f"{prefix}.{name}" if prefix else name
        yield local, target if alias or module else local


@dataclass
class Structure:
    facts: dict[str, Facts]
    imports: dict[str, dict[str, str]]


def analyze(snapshot) -> Structure:
    facts = {s.first.symbol_id: Facts(s) for s in symbols(snapshot.dense)}
    starts = defaultdict(dict)
    for item in facts.values():
        chunk = item.symbol.first
        starts[chunk.file_path][chunk.start_line] = item
    imports = {}
    parser = Parser(PYTHON)
    for path, lines in starts.items():
        root = parser.parse(snapshot.files[path].encode()).root_node
        aliases = imports[path] = {}
        module_lines = {}
        for item in lines.values():
            if item.symbol.first.symbol_name.startswith("<module>:"):
                item.kind = "module"
                for fragment in item.symbol.fragments:
                    for line in range(fragment.start_line, fragment.end_line + 1):
                        module_lines[line] = item
        stack = list(root.named_children)
        while stack:
            node = stack.pop()
            if node.type in {"import_statement", "import_from_statement"} and not node.has_error:
                owner = module_lines.get(node.start_point.row + 1)
                for local, target in read_import(node, path):
                    aliases[local] = target if aliases.get(local, target) == target else ""
                    if owner:
                        owner.references.add(("imports", target))
                continue
            owner = module_lines.get(node.start_point.row + 1)
            if owner and not node.has_error:
                inspect_body(owner, node)
                continue
            item = lines.get(node.start_point.row + 1)
            if node.type == "decorated_definition":
                node = node.child_by_field_name("definition")
            if not node or node.type not in DEFINITIONS:
                continue
            body = node.child_by_field_name("body")
            if not body:
                continue
            if node.type == "class_definition":
                stack.extend(body.named_children)
            if not item or node.has_error:
                continue
            name = node.child_by_field_name("name")
            if not name or name.text.decode() != item.symbol.first.symbol_name.split(".")[-1]:
                continue
            item.kind = node.type
            params = node.child_by_field_name("parameters")
            if params:
                item.parameters = sum(
                    c.type not in {"keyword_separator", "positional_separator", "comment"}
                    for c in params.named_children
                )
            bases = node.child_by_field_name("superclasses")
            if bases:
                item.references.update(
                    ("inherits", c.text.decode())
                    for c in bases.named_children
                    if c.type in {"identifier", "attribute"}
                )
            parts = item.symbol.fragments
            item.complete = parts[-1].end_line == node.end_point.row + 1 and all(
                b.start_line == a.end_line + 1 for a, b in zip(parts, parts[1:])
            )
            inspect_body(item, body)
    return Structure(facts, imports)


def source(item: Facts):
    return item.symbol.first.model_dump(
        include={"symbol_id", "symbol_name", "chunk_id", "file_path", "start_line", "end_line"}
    )


def cosine(left: Facts, right: Facts):
    similarity = sum(a * b for a, b in zip(left.symbol.vector, right.symbol.vector, strict=True))
    return max(-1.0, min(1.0, similarity))
