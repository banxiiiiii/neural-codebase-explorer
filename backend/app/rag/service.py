from threading import Lock

from app.ingestion.splitting import source_text
from app.rag.context import SYSTEM_PROMPT, assemble_context
from app.rag.provider import AnswerProvider, LLMConfig, OllamaProvider, ProviderUnavailable
from app.retrieval.results import search_result
from app.schemas.explanation import AskResponse, Citation, ExplanationStatus, GeneratedAnswer
from app.schemas.search import SearchResult
from app.storage.models import Snapshot


class InvalidAnswer(ValueError):
    pass


class ExplanationBusy(RuntimeError):
    pass


class ExplanationService:
    def __init__(self, config: LLMConfig, provider: AnswerProvider | None = None):
        self.config = config
        self.provider = provider or OllamaProvider(config)
        self.lock = Lock()

    def status(self) -> ExplanationStatus:
        return ExplanationStatus(
            enabled=self.config.enabled,
            provider=self.config.provider,
            model=self.config.model or None,
            source_destination="ollama_loopback" if self.config.enabled else "none",
            message=(
                "Explanations send bounded retrieved snippets to the configured Ollama loopback service."
                if self.config.enabled
                else "Explanations are disabled. Configure an installed local Ollama model and source permission; search works without an LLM or API key."
            ),
        )

    def answer(self, repo_id: str, snapshot: Snapshot, question: str,
               results: list[SearchResult]) -> AskResponse:
        if not self.config.enabled:
            raise ProviderUnavailable("Explanations are disabled")
        chunks = {chunk.chunk_id: chunk for chunk in snapshot.dense.chunks}
        for hit in results:
            chunk = chunks.get(hit.chunk_id)
            if (
                chunk is None
                or search_result(chunk, hit.score) != hit
                or chunk.repo_id != repo_id
                or chunk.index_version != snapshot.version
                or hit.code
                != source_text(
                    snapshot.files[hit.file_path].split("\n"), hit.start_line, hit.end_line
                )
            ):
                raise InvalidAnswer("Explanation evidence does not match its completed snapshot")
        payload, selected = assemble_context(question, results)
        empty = AskResponse(
            repo_id=repo_id,
            index_version=snapshot.version,
            status="insufficient_evidence",
            answer="There is not enough indexed evidence to answer this question.",
            citations=[],
        )
        if not selected:
            return empty
        if not self.lock.acquire(blocking=False):
            raise ExplanationBusy("Another explanation is generating. Try again shortly.")
        try:
            raw = self.provider.generate(
                SYSTEM_PROMPT, payload, GeneratedAnswer.model_json_schema()
            )
        finally:
            self.lock.release()
        try:
            if len(raw.encode()) > 32768:
                raise InvalidAnswer("Explanation output exceeded its budget")
            generated = GeneratedAnswer.model_validate_json(raw)
            if generated.abstain:
                if generated.claims:
                    raise InvalidAnswer("Abstention cannot include claims")
                return empty
            if not generated.claims:
                raise InvalidAnswer("Uncited empty response")
            available = {hit.chunk_id: hit for hit in selected}
            citations, paragraphs = [], []
            for claim in generated.claims:
                numbers = []
                for reference in claim.citations:
                    hit = available.get(reference.chunk_id)
                    if (
                        hit is None
                        or not hit.start_line
                        <= reference.start_line
                        <= reference.end_line
                        <= hit.end_line
                    ):
                        raise InvalidAnswer("Citation outside supplied evidence")
                    code = source_text(
                        snapshot.files[hit.file_path].split("\n"),
                        reference.start_line,
                        reference.end_line,
                    )
                    if not reference.quote.strip() or reference.quote not in code:
                        raise InvalidAnswer("Citation quote does not occur in its source lines")
                    citation = Citation(
                        chunk_id=hit.chunk_id,
                        file_path=hit.file_path,
                        symbol_name=hit.symbol_name,
                        commit_sha=hit.commit_sha,
                        start_line=reference.start_line,
                        end_line=reference.end_line,
                    )
                    if citation not in citations:
                        citations.append(citation)
                    numbers.append(str(citations.index(citation) + 1))
                paragraphs.append(claim.text + " [" + ", ".join(dict.fromkeys(numbers)) + "]")
            return empty.model_copy(
                update={
                    "status": "answered",
                    "answer": "\n\n".join(paragraphs),
                    "citations": citations,
                }
            )
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            raise InvalidAnswer("Explanation citations could not be validated") from exc
