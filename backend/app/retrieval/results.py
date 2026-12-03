from app.schemas.code_chunk import CodeChunk
from app.schemas.search import SearchResult


def search_result(chunk: CodeChunk, score: float) -> SearchResult:
    """All retrieval modes return the original winning fragment without reconstruction."""
    return SearchResult(
        chunk_id=chunk.chunk_id, symbol_id=chunk.symbol_id, file_path=chunk.file_path,
        symbol_name=chunk.symbol_name, commit_sha=chunk.commit_sha,
        start_line=chunk.start_line, end_line=chunk.end_line, code=chunk.code, score=score,
    )
