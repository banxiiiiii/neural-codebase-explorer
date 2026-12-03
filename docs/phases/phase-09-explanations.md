# Phase 9 — Optional source-grounded explanations

Date: 2026-11-29  
Owner: Codex  
State: Engineering implemented and automated checks passed without an API key.
Actual Ollama/model compatibility and human-reviewed answer quality remain pending.
The user scheduled the live provider API/model check for Phase 11 during Phase 10 work.
Generation stays disabled by default. User browser acceptance and human review are
deferred until the system is built and integrated.

## Focus and implementation decision

Build the optional explanation feature now without making an LLM account or key a
dependency of search. The user asked whether to skip the phase because no API key
is available. The implementation separates provider integration from evidence and
answer handling, tests it with deterministic injected providers, and offers an
optional keyless loopback Ollama adapter. No model/service was installed, started,
downloaded, or contacted during this phase. A test answer is never exposed as a
production fallback. Live generation is pending verification rather than claimed
complete from mocks.

Existing Section 6 chunk/search/source schemas, embedding/chunking versions, and
stored snapshot formats remain unchanged. `/api/ask` adds repository/version/status
metadata to the proposal's answer/citations response so source navigation retains
the completed snapshot identity. API docs and frontend types were updated together.

## What was built

1. Explicit disabled/ollama configuration, named model, source-transmission permission,
   and timeout validation. Missing model or permission keeps generation disabled.
   Search has no new credential or LLM dependency.
2. A provider-neutral `AnswerProvider.generate(system, evidence, schema)` interface.
   The optional transport uses fixed `127.0.0.1:11434`, `/api/chat`, a JSON schema,
   temperature zero, no streaming/tools/auth header/model pull, and bounded request,
   response, output, and connection/generation times. Provider failures become safe
   errors without exposing raw responses or source prompts.
3. Whole-snippet evidence assembly under 24,000 UTF-8 JSON bytes, with chunk IDs,
   symbols, paths, and one-based inclusive ranges. Nonfitting snippets are skipped.
   Repository text is explicitly untrusted data in the system instructions.
4. Snapshot-bound generation: HTTP composition captures one completed snapshot,
   uses shared dense/lexical/hybrid retrieval, and validates every returned hit against
   original chunks/source before calling the model. Concurrent reindexing retains
   that original snapshot reference through answer validation. Explicit stale versions
   fail before generation. Search behavior was regression-tested after extracting
   the shared retrieval dispatch.
5. Structured claims, abstention, and citation checks. Every claim requires references
   to supplied chunk IDs/ranges and an exact nonblank quote from those captured lines.
   Server metadata supplies path/symbol/revision and numbering. Invalid output is
   rejected in full. No evidence/valid abstention returns `insufficient_evidence`.
   One generation is allowed per process; concurrent requests get a retryable 503.
6. A separate explanation panel with capability/disabled messaging, generation/error
   state, escaped answer text, citation buttons, version-pinned captured source,
   inclusive highlighting, loading/close controls, and stale-request invalidation.
   Model failures do not disable ordinary search. Capability failure state is kept
   separately so editing a query cannot erase the availability error.

## Module responsibilities and interfaces

| Module | Responsibility |
| --- | --- |
| `backend/app/rag/provider.py` | Validated settings, provider protocol/errors, optional bounded loopback HTTP transport |
| `backend/app/rag/context.py` | Pure bounded evidence JSON assembly and untrusted-source instructions |
| `backend/app/rag/service.py` | Snapshot evidence checks, generation gate, structured answer validation, trusted citation construction |
| `backend/app/schemas/explanation.py` | HTTP requests/responses and internal strict model-output schema |
| `backend/app/config.py` | Environment composition with a disabled default |
| `backend/app/main.py` | One-snapshot retrieval orchestration, capability/ask routes, HTTP error mapping |
| `frontend/src/api.ts` | Matching HTTP types/client; existing version-pinned source interface reused |
| `frontend/src/explanations.tsx` | Explanation availability, request state, answer rendering, citation/source navigation |
| `frontend/src/main.tsx` | Supplies selected repository/version/question/mode to the independent panel |
| `backend/tests/test_explanations.py` | Injected-provider and transport contract/consistency/failure checks |
| `frontend/tests/explanations.test.tsx` | Escaped answer/citation rendering, abstention, request/version/source error contracts |

Provider replacement does not change citation authority, retrieval algorithms,
or source storage. A future hosted adapter needs explicit configuration/privacy
behavior and tests in addition to implementing the protocol. No hosted adapter
or API-key management was added in this increment.

## Verification

Environment: Windows, Python 3.13.17 in `.local/phase1-backend`, existing local Node
toolchain. TestClient checks used permitted loopback access. Embedders and answer
providers are injected for ordinary tests; source fixtures are small and original.

| Check | Actual outcome |
| --- | --- |
| `python -m pytest tests/test_explanations.py -q` | 21 passed; no LLM/network/model download |
| `python -m pytest -m 'not pretrained' -q -o faulthandler_timeout=20` | 267 passed, 11 skipped, 2 deselected |
| `python -m ruff check .` | Passed |
| Cached `NCE_TEST_PRETRAINED=1 python -m pytest -m pretrained -q -o faulthandler_timeout=30` | 2 passed, 278 deselected; existing Jina embedding cache, offline mode |
| `npm test` | 21 passed |
| `npm run build` | TypeScript and production build passed |

Backend explanation cases cover disabled/no-key behavior without provider calls,
all three retrieval modes, exact snapshot/range source mapping, stale/unknown/invalid
requests, fabricated IDs/ranges/quotes, uncited/malformed claims, empty evidence,
abstention, provider outage, single-generation concurrency, reindex publication
during generation, fixed loopback/keyless request structure, response/error/timeout/
truncation limits, explicit environment permission, UTF-8 whole-snippet budgets,
and CRLF citation subranges. Existing search/storage/recovery checks also pass.
Frontend tests cover escaping, inclusive labels, abstention without citation links,
capability/request fields, encoded paths, and stale source errors. Hook-driven UI
interaction and browser navigation still require the deferred acceptance pass.

The 11 ordinary-suite skips remain 9 production POSIX integrations and 2 opt-in
live GitHub checks. Cached pretrained tests exercise the embedding/search pipeline,
not a generative LLM. An initial optional `HF_HOME` assignment referenced a missing
directory; the run used the existing `SENTENCE_TRANSFORMERS_HOME=.local/models`
cache successfully with `HF_HUB_OFFLINE=1`. No download was enabled. The existing
Starlette TestClient deprecation warning remains; it did not fail checks.

## Limitations and remaining work

- A real Ollama service/model was unavailable and untested. Installed model support
  for the schema, output budgets, response time, and context must be verified later.
  Configuration status is not a service health check.
- Exact quotes and locations establish citation validity, not semantic entailment.
  No groundedness, factual-correctness, or injection-resistance claim is made.
  Human-reviewed explanation examples and abstention failures remain final acceptance
  work, alongside the separately provisional retrieval benchmark.
- The app only contacts loopback, but an operator-controlled service/model alias
  could forward data elsewhere. The blocked `cloud` name substring is not proof of
  local-only execution. Source permission and service configuration are both required.
- Byte budgets are not tokenizer budgets. The adapter requests 8192 context and
  1000 output tokens; input may exceed a particular tokenizer/model's effective
  context. Output-length truncation is rejected. Connection timeout and exchange
  deadline are separate; total can approach twice the setting. The service may
  continue inference after the connection closes.
- No chat history, answer persistence, streaming, hosted provider, or model/service
  lifecycle management. Search remains the required deliverable.
- Production POSIX scanner verification, clean-environment onboarding, human review,
  and user browser acceptance remain tracked in Phases 10–11.

Next engineering phase: **Phase 10 — integration and hardening**. Keep explanations
disabled until a suitable model is explicitly configured; the absence of an API
key does not block subsequent development. See [setup/limits](../explanations.md)
and [API contract](../api-contract.md#optional-explanations-phase-9).
