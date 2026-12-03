"""Model-independent source budgets; fragments always contain whole physical lines."""

from collections.abc import Iterator

MAX_CHUNK_LINES = 80
MAX_CHUNK_BYTES = 4096


def source_text(lines: list[str], start: int, end: int) -> str:
    return "\n".join(lines[start - 1:end]).removesuffix("\r")


def split_source_range(
    lines: list[str], start: int, end: int, *,
    max_lines: int = MAX_CHUNK_LINES, max_bytes: int = MAX_CHUNK_BYTES,
) -> Iterator[tuple[int, int]]:
    if max_lines < 1 or max_bytes < 1:
        raise ValueError("Source budgets must be positive")
    if not 1 <= start <= end <= len(lines):
        raise ValueError("Invalid source range")
    first = None
    raw_bytes = 0
    for number in range(start, end + 1):
        line = lines[number - 1]
        size = len(line.encode("utf-8"))
        final_cr = int(line.endswith("\r"))
        if size - final_cr > max_bytes:
            # A partial line cannot preserve this schema's exact inclusive line
            # range. Omit it, close the preceding fragment, then resume afterward.
            if first is not None:
                yield first, number - 1
                first = None
            continue
        if first is not None and (
            number - first + 1 > max_lines or raw_bytes + 1 + size - final_cr > max_bytes
        ):
            yield first, number - 1
            first = None
        if first is None:
            first, raw_bytes = number, size
        else:
            raw_bytes += 1 + size
    if first is not None:
        yield first, end
