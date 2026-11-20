import hashlib
import json
from collections import Counter
from collections.abc import Iterator

import tree_sitter_python
from tree_sitter import Language, Node, Parser

from app.schemas.code_chunk import CodeChunk

CHUNKING_VERSION = "python-definitions-v1"
PYTHON = Language(tree_sitter_python.language())


def stable_hash(*parts: str) -> str:
    payload = json.dumps(parts, ensure_ascii=True, separators=(",", ":")).encode()
    return hashlib.sha256(payload).hexdigest()


def _functions(
    source: bytes, block: Node, parents: tuple[str, ...] = ()
) -> Iterator[tuple[Node, tuple[str, ...]]]:
    for node in block.named_children:
        definition = node
        if node.type == "decorated_definition":
            definition = node.child_by_field_name("definition")
            if definition is None:
                continue
        if definition.type not in {"function_definition", "class_definition"}:
            continue
        name_node = definition.child_by_field_name("name")
        if name_node is None or name_node.is_missing:
            continue
        name = source[name_node.start_byte : name_node.end_byte].decode("utf-8")
        symbol = (*parents, name)
        if definition.type == "class_definition":
            body = definition.child_by_field_name("body")
            if body is not None:
                yield from _functions(source, body, symbol)
        elif not node.has_error:
            yield node, symbol


def chunk_python(
    code: str, *, file_path: str, repo_id: str, index_version: str, commit_sha: str
) -> Iterator[CodeChunk]:
    source = code.encode("utf-8")
    # Tree-sitter rows count LF even in CRLF files. Keep indentation and trailing comments.
    lines = code.split("\n")
    parser = Parser(PYTHON)
    seen: Counter[tuple[str, ...]] = Counter()
    for node, qualified in _functions(source, parser.parse(source).root_node):
        parent = ".".join(qualified[:-1])
        name = ".".join(qualified)
        ordinal = seen[qualified]
        seen[qualified] += 1
        symbol_id = stable_hash(repo_id, file_path, name, str(ordinal))
        start = node.start_point.row + 1
        end = node.end_point.row + (node.end_point.column > 0)
        original = "\n".join(lines[start - 1 : end]).removesuffix("\r")
        context = [f"File: {file_path}", f"Symbol: {name}", "Language: python"]
        if parent:
            context.insert(1, f"Class: {parent}")
        yield CodeChunk(
            chunk_id=stable_hash(repo_id, index_version, symbol_id, "0"),
            repo_id=repo_id,
            index_version=index_version,
            commit_sha=commit_sha,
            file_path=file_path,
            symbol_id=symbol_id,
            symbol_name=name,
            chunk_type="method" if parent else "function",
            start_line=start,
            end_line=end,
            code=original,
            embedding_text="\n".join(context) + "\n\n" + original,
            content_hash=stable_hash(original),
        )
