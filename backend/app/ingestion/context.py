"""Bound structural metadata independently from original displayed source."""

MAX_CONTEXT_BYTES = 1024
MAX_IMPORTS = 4


def clip_utf8(text: str, limit: int) -> str:
    encoded = text.encode("utf-8")
    if len(encoded) <= limit:
        return text
    if limit < 3:
        return encoded[:limit].decode("utf-8", errors="ignore")
    return encoded[:limit - 3].decode("utf-8", errors="ignore") + "…"


def build_context(
    *, file_path: str, symbol_name: str, parent: str, signature: str,
    parent_signature: str, imports: tuple[str, ...],
) -> str:
    fields = [
        ("File", file_path, 192), ("Class", parent, 128),
        ("Symbol", symbol_name, 192), ("Language", "python", 16),
        ("Signature", signature, 256), ("Parent", parent_signature, 192),
        ("Imports", "; ".join(imports[:MAX_IMPORTS]), 256),
    ]
    rows: list[str] = []
    used = 0
    for label, value, cap in fields:
        value = " ".join(value.split())
        if not value:
            continue
        prefix = label + ": "
        remaining = MAX_CONTEXT_BYTES - used - bool(rows) - len(prefix.encode("utf-8"))
        if remaining < 3:
            continue
        row = prefix + clip_utf8(value, min(cap, remaining))
        used += len(row.encode("utf-8")) + bool(rows)
        rows.append(row)
    return "\n".join(rows)
