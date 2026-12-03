import hashlib
import json
from collections import Counter
from collections.abc import Iterator
from typing import Literal

import tree_sitter_python
from tree_sitter import Language, Node, Parser

from app.ingestion.context import MAX_IMPORTS, build_context, clip_utf8
from app.ingestion.diagnostics import DiagnosticCollector
from app.ingestion.splitting import (
    MAX_CHUNK_BYTES,
    MAX_CHUNK_LINES,
    source_text,
    split_source_range,
)
from app.schemas.code_chunk import CodeChunk

CHUNKING_VERSION = "python-definitions-v7-reports"
DefinitionKind = Literal["function", "method", "class", "module"]
MAX_MODULE_LINES = MAX_CHUNK_LINES
MAX_MODULE_BYTES = MAX_CHUNK_BYTES
PYTHON = Language(tree_sitter_python.language())


def stable_hash(*parts: str) -> str:
    payload = json.dumps(parts, ensure_ascii=True, separators=(",", ":")).encode()
    return hashlib.sha256(payload).hexdigest()


def _definitions(
    source: bytes, block: Node, parents: tuple[str, ...] = (), parent_signature: str = "",
    diagnostics: DiagnosticCollector | None = None, file_path: str = "",
) -> Iterator[tuple[Node, tuple[str, ...], DefinitionKind, str, str]]:
    for node in block.named_children:
        definition = node
        if node.type == "decorated_definition":
            definition = node.child_by_field_name("definition")
            if definition is None:
                if diagnostics is not None:
                    diagnostics.add("definition_omitted", file_path, *_range(node))
                continue
        if definition.type not in {"function_definition", "class_definition"}:
            continue
        name_node = definition.child_by_field_name("name")
        if name_node is None or name_node.is_missing:
            if diagnostics is not None:
                diagnostics.add("definition_omitted", file_path, *_range(node))
            continue
        name = source[name_node.start_byte : name_node.end_byte].decode("utf-8")
        symbol = (*parents, name)
        signature = _signature(source, definition)
        if node.has_error and diagnostics is not None:
            diagnostics.add("definition_omitted", file_path, *_range(node), ".".join(symbol))
        if definition.type == "class_definition":
            if not node.has_error:
                yield node, symbol, "class", signature, parent_signature
            body = definition.child_by_field_name("body")
            if body is not None:
                yield from _definitions(source, body, symbol, signature, diagnostics, file_path)
        elif not node.has_error:
            yield node, symbol, "method" if parents else "function", signature, parent_signature


def _signature(source: bytes, definition: Node) -> str:
    body = definition.child_by_field_name("body")
    header = source[definition.start_byte:body.start_byte].decode("utf-8") if body else ""
    return clip_utf8(" ".join(header.split()), 256)


def _imports(source: bytes, root: Node) -> tuple[str, ...]:
    selected: list[str] = []
    seen: set[str] = set()
    for node in root.named_children:
        if node.type not in {"import_statement", "import_from_statement", "future_import_statement"}:
            continue
        if node.has_error:
            continue
        text = " ".join(source[node.start_byte:node.end_byte].decode("utf-8").split())
        if text not in seen:
            seen.add(text)
            selected.append(clip_utf8(text, 256))
            if len(selected) == MAX_IMPORTS:
                break
    return tuple(selected)


def _range(node: Node) -> tuple[int, int]:
    start = node.start_point.row + 1
    return start, max(start, node.end_point.row + (node.end_point.column > 0))


def _syntax_diagnostics(root: Node, file_path: str, last_line: int,
                        diagnostics: DiagnosticCollector) -> None:
    pending = [(root, False)]
    while pending:
        node, inside_error = pending.pop()
        if (node.is_error and not inside_error) or node.is_missing:
            start, end = _range(node)
            diagnostics.add(
                "missing_syntax" if node.is_missing else "syntax_error", file_path,
                min(start, last_line), min(end, last_line),
            )
        if node.has_error:
            # Include anonymous punctuation: missing ':' and ')' are not named nodes.
            # Collapse nested ERROR nodes into the outer recovery region, while
            # still visiting anonymous missing tokens inside that region.
            pending.extend((child, inside_error or node.is_error)
                           for child in reversed(node.children))


def _module_ranges(root: Node, lines: list[str], diagnostics: DiagnosticCollector | None = None,
                   file_path: str = "") -> Iterator[tuple[int, int]]:
    """Group adjacent statements; leave oversized statements to the shared splitter."""
    invalid = [_range(node) for node in root.named_children if node.has_error]
    current: tuple[int, int] | None = None

    def fits(start: int, end: int) -> bool:
        return end - start + 1 <= MAX_MODULE_LINES and (
            len(source_text(lines, start, end).encode("utf-8")) <= MAX_MODULE_BYTES
        )

    for node in root.named_children:
        if node.type == "comment":
            continue
        start, end = _range(node)
        excluded = node.type in {
            "function_definition", "class_definition", "decorated_definition", "ERROR"
        } or node.has_error or any(start <= b and end >= a for a, b in invalid)
        if excluded or not fits(start, end):
            if excluded and diagnostics is not None and node.type not in {
                "function_definition", "class_definition", "decorated_definition"
            }:
                diagnostics.add("module_statement_omitted", file_path, start, end)
            if current is not None:
                yield current
                current = None
            if not excluded:
                yield start, end
            continue
        if current is not None and start <= current[1] + 1 and fits(current[0], end):
            current = current[0], end
        else:
            if current is not None:
                yield current
            current = start, end
    if current is not None:
        yield current


def chunk_python(
    code: str, *, file_path: str, repo_id: str, index_version: str, commit_sha: str,
    diagnostics: DiagnosticCollector | None = None,
) -> Iterator[CodeChunk]:
    source = code.encode("utf-8")
    # Tree-sitter rows count LF even in CRLF files. Keep indentation and trailing comments.
    lines = code.split("\n")
    parser = Parser(PYTHON)
    root = parser.parse(source).root_node
    if diagnostics is not None:
        last_line = max(1, len(lines) - int(code.endswith("\n")))
        _syntax_diagnostics(root, file_path, last_line, diagnostics)
    imports = _imports(source, root)
    definitions = [
        (*_range(node), qualified, kind, signature, parent_signature)
        for node, qualified, kind, signature, parent_signature in _definitions(
            source, root, diagnostics=diagnostics, file_path=file_path
        )
    ]
    definitions.extend(
        (start, end, ("<module>",), "module", "", "")
        for start, end in _module_ranges(root, lines, diagnostics, file_path)
    )
    if diagnostics is not None:
        for number, line in enumerate(lines, 1):
            if len(line.removesuffix("\r").encode("utf-8")) > MAX_CHUNK_BYTES and any(
                start <= number <= end for start, end, *_ in definitions
            ):
                # Count each omitted physical line once, even inside overlapping
                # class/method ranges. Comment-only or syntax-rejected regions differ.
                diagnostics.add("line_omitted", file_path, number, number)
    seen: Counter[tuple[DefinitionKind, tuple[str, ...]]] = Counter()
    for start, end, qualified, kind, signature, parent_signature in sorted(
        definitions, key=lambda item: item[0]
    ):
        parent = ".".join(qualified[:-1])
        name = ".".join(qualified)
        ordinal = seen[kind, qualified]
        seen[kind, qualified] += 1
        # Classes and module blocks have separate namespaces. Existing callable
        # IDs stay stable when additional chunk kinds are introduced.
        symbol_id = (
            stable_hash(repo_id, file_path, kind, name, str(ordinal))
            if kind in {"class", "module"} else stable_hash(repo_id, file_path, name, str(ordinal))
        )
        if kind == "module":
            name = f"<module>:{ordinal + 1}"
        context = build_context(
            file_path=file_path, symbol_name=name, parent=parent, signature=signature,
            parent_signature=parent_signature, imports=imports,
        )
        ranges = list(split_source_range(lines, start, end))
        for part, (first, last) in enumerate(ranges):
            original = source_text(lines, first, last)
            yield CodeChunk(
                chunk_id=stable_hash(repo_id, index_version, symbol_id, str(part)),
                repo_id=repo_id,
                index_version=index_version,
                commit_sha=commit_sha,
                file_path=file_path,
                symbol_id=symbol_id,
                symbol_name=name,
                chunk_type=kind if ranges == [(start, end)] else "subchunk",
                start_line=first,
                end_line=last,
                code=original,
                embedding_text=context + "\n\n" + original,
                content_hash=stable_hash(original),
            )
