"""Check source/chunk agreement at durable snapshot boundaries, without file I/O."""

from collections.abc import Mapping, Sequence

from app.ingestion.chunker import stable_hash
from app.ingestion.splitting import source_text
from app.schemas.code_chunk import CodeChunk


def validate_source_chunks(
    repo_id: str,
    version: str,
    commit_sha: str,
    files: Mapping[str, str],
    chunks: Sequence[CodeChunk],
) -> None:
    lines = {}
    for path, code in files.items():
        if any(part in {"", ".", ".."} for part in path.split("/")) or "\0" in path:
            raise ValueError("Snapshot source paths must be captured relative paths")
        lines[path] = code.split("\n")
    identifiers = set()
    for chunk in chunks:
        if (
            chunk.repo_id != repo_id
            or chunk.index_version != version
            or chunk.commit_sha != commit_sha
            or chunk.file_path not in lines
        ):
            raise ValueError("Stored chunks do not match repository/version metadata")
        if chunk.chunk_id in identifiers:
            raise ValueError("Snapshot contains duplicate chunk IDs")
        identifiers.add(chunk.chunk_id)
        source = lines[chunk.file_path]
        if (
            not 1 <= chunk.start_line <= chunk.end_line <= len(source)
            or chunk.code != source_text(source, chunk.start_line, chunk.end_line)
            or chunk.content_hash != stable_hash(chunk.code)
        ):
            raise ValueError("Snapshot chunk text/range/hash does not match captured source")
