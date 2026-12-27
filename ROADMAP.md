# Neural Codebase Explorer roadmap

Last updated: 2026-12-27

[中文实现详解、实验数据与验收进度](docs/implementation.zh-CN.md)

Final acceptance targets **Windows 11** at the user's request. Linux, macOS,
and WSL checks are out of scope for this delivery. Earlier reports describe
the original cross-platform plan. The CI matrix remains configured.

This file tracks implementation and release readiness against the
[project proposal](neural_codebase_explorer_proposal.md). The Section 14 initial
slice is implemented. Later phases are separate increments; listing them here
does not mean implementation has started.

## Goal

Deliver a locally runnable, read-only Python code search application that imports
local folders and supported public Git repositories, returns relevant source
through dense, BM25, and hybrid retrieval, and opens exact indexed source lines.
Provide a reproducible retrieval benchmark. Source-grounded LLM explanations are
optional and must not block the search deliverable.

## Tracking rules

- `[x]` means implementation exists in the reviewed source; it does not imply a
  fresh runtime verification. Record verification separately.
- `[ ]` means work or verification remains.
- Phase states: `Implemented; verification pending`, `Not started`, `In progress`,
  `Blocked`, or `Verified complete`.
- Phase 11 verified the browser workflow on Windows with headless Chrome.
  The user's manual acceptance and physical picker interaction remain open.
- The user asked to use automated benchmark verification for delivery. Keep
  judgments as drafts and results provisional until independent human review occurs.
- When starting a phase, record an owner and change its state. When finishing,
  record the change/PR, commands and outcomes, acceptance evidence, and limitations.
- Preserve the Section 6 schema and one-based, inclusive source ranges. Update
  API documentation and frontend types together when changing contracts.
- Treat imported code as data. Never execute it. Keep search and source previews
  on the same completed snapshot.
- Inject embedding backends into tests. Keep pretrained downloads opt-in.
- Run the checks in README.md for each implementation increment. Do not mark a
  phase verified complete based only on code inspection.

## Current working state

| Capability | State | Evidence / limitation |
| --- | --- | --- |
| FastAPI contracts and endpoints | Implemented | `backend/app/main.py`, `backend/app/schemas/` |
| Restricted local Python imports | Implemented; native Windows verified | Shared policy; POSIX descriptors and Windows parent-relative handles; junction/reparse guards, exclusions and limits |
| Function/method/class/module parsing | Implemented | Definitions, subchunks, context, persisted scan/parser reports, grouped hits; tasks 4.1–4.8 implemented |
| Background indexing and snapshot activation | Persisted and verified | Single worker; SQLite publication transaction; interrupted-job recovery |
| In-memory dense retrieval | Implemented | Cosine ranking with deterministic ties and shared result grouping |
| BM25 lexical retrieval | Verified for portable retrieval | Same saved chunks/text; identifier-aware terms, deterministic snapshot rebuild, API/UI mode selection |
| Offline embedding backend | Implemented | Token hashing; pipeline/demo encoder, not pretrained semantic retrieval |
| Jina pretrained adapter | CPU feasibility verified | Real inference, cache-only run, resource measurements, and model/API smoke tests; see Phase 2 report |
| React search and source preview | Implemented | Request-owned search/source state, cancellable/resumable import polling, refresh/empty/error states, background-index searches, grouped results, keyboard-accessible source previews |
| Query intent and routing | Implemented | Five labels plus abstention. Auto uses a local nearest-neighbor policy. Fixed modes remain available. |
| Graph, Clones and Anomalies | Implemented | Versioned local analysis with source links. Candidate quality remains provisional. |
| Stage A | Implemented | Dashboard, provisional vote estimates, suggested reviews and per-hit score explanations. See Phase 24–27 reports. |
| Stage B | Implemented | Opt-in GraphSAGE, change impact, query expansion and temporary embedding adapter previews. Evidence remains provisional. |
| Tests and CI workflow | Windows 11 automated checks passed | [Phase 11](docs/phases/phase-11-delivery.md) verified a clean install with the permitted gRPC wheel, 396 backend passes, 4 skips and 5 deselections, both Ruff checks, 51 frontend tests, the production build and headless Chrome. Remote CI unverified. |
| SQLite/Qdrant persistence | Verified | Source, chunks, jobs, vectors, restart/crash recovery, cleanup; see Phase 3 report |
| Public GitHub import | Implemented | Anonymous bounded commit archives, Git blob verification, commit-pinned links. Browser acceptance pending. |
| Hybrid RRF retrieval | Verified for portable retrieval | Configurable ungrouped candidates, exact chunk-level RRF, shared grouping after fusion, all three UI modes |
| Retrieval benchmark | Source audit and provisional rescore complete | 3 pinned repositories, 60 draft queries, 75 checked judgments and 556 source chunks. [Updated metrics](experiments/results/phase11-source-audit/comparison.md). |
| Optional RAG | Engineering implemented; disabled by default | Keyless optional loopback Ollama adapter, bounded context, validated citations and source panel; injected-provider tests pass; live model/answer-quality verification pending |

Current limits: one process per data directory; native Windows local-drive capture
is verified. Linux/macOS execution is unverified and out of scope. Shared source can be
developed on all three OSes using native dependencies and separate runtime state;
local folders/public GitHub default branches and dense/lexical/hybrid modes are supported.
Restart restores complete indexes and fails interrupted jobs with a retry message.
Unsupported remote sources are rejected. Neural reranking is optional for hybrid searches.

## Stage B · Phases 28–31

Owner: Codex. Implemented and tested automatically on Windows 11. The
[demo guide](docs/ml-demo.md#stage-b-experiments) covers all four methods.

- [x] [Phase 28](docs/phases/phase-28-graphsage.md) trains GraphSAGE on the
  selected snapshot. In the offline demo it scored 3/6 against 4/6 for the
  original embedding baseline. It remains experimental.
- [x] [Phase 29](docs/phases/phase-29-impact.md) prioritizes reverse dependency
  paths for signature and behavior changes with authored examples.
- [x] [Phase 30](docs/phases/phase-30-expansion.md) compares BM25 with an
  expanded query and shows which symbol terms contributed.
- [x] [Phase 31](docs/phases/phase-31-adapter.md) trains a low-rank query
  projection on live feedback. The demo improved from 4/6 to 6/6 simulated
  preferences. No preview is activated automatically.

## Stage A · Phases 24–27

Owner: Codex. Implemented and checked on Windows 11. Independent human
evaluation and manual acceptance remain open.

- [x] [Phase 24](docs/phases/phase-24-evaluation.md) compares recorded
  retrieval methods and intent metrics, summarizes local runs and exports JSON.
- [x] [Phase 25](docs/phases/phase-25-confidence.md) validates local vote
  estimates against a baseline before displaying them.
- [x] [Phase 26](docs/phases/phase-26-active-learning.md) suggests one
  unjudged result at a time. Only explicit votes enter training.
- [x] [Phase 27](docs/phases/phase-27-explainability.md) displays initial
  score components and distinguishes feedback-driven changes.

## Phase 23 · Code anomaly detection

- [x] Score complete functions and methods with a local Isolation Forest.
- [x] Show observed metrics and medians. [Report](docs/phases/phase-23-anomalies.md)
  covers repeatability, subsampling and insufficient data.

## Phase 22 · Semantic clone candidates

- [x] Train a local logistic pair classifier on 96 original example pairs.
- [x] Compare indexed implementations and retain the selected original during
  review. [Report](docs/phases/phase-22-clones.md) includes regression cases.

## Phase 21 · Graph-based code understanding

- [x] Extract static relationships and rank direct and two-step neighbors.
- [x] Follow versioned source links. [Report](docs/phases/phase-21-graph.md)
  covers imports, calls, references, inheritance, ambiguous names and the
  loop-analysis crash fixed across five endpoints.

## Phase 20 · Intelligent search routing

- [x] Offer opt-in Auto routing with method, explanation and encoder fallback.
- [x] Confirm parity with each selected manual mode. [Report](docs/phases/phase-20-routing.md)
  records the authored preferences and verification limits.

## Phase 19 · Query intent classification

Owner: Codex. Implemented and checked on Windows 11.

- [x] Classify submitted queries locally and display an advisory prediction.
- [x] Preserve the selected retrieval policy and verify identical results with classification disabled.
- [x] Evaluate on 50 separate original queries. [Report](docs/phases/phase-19-query-intent.md) records 42 correct, 3 wrong and 5 uncertain. Results are provisional.

## Phase 18 · Import selection

- [x] Offer a native folder picker, single Python file picker and public GitHub link entry.
- [x] Restrict single-file capture to the selected workspace file and verify snapshot previews.
- [ ] Complete user acceptance of Windows dialogs and browser interaction in Phase 11.

## Increment verification on Windows 11

Phase 11 acceptance remains separate. Later feature increments use their own reports.

- [Phase 12 · Neural reranking](docs/phases/phase-12-reranking.md) — Codex. 319 backend passed, 4 skipped, 2 deselected. Ruff passed. 29 frontend passed and production build passed. Qwen weights are not cached. Live reranker latency and ranking quality remain unverified.
- [Phase 13 · Whole repository map](docs/phases/phase-13-map.md) — Codex. 321 backend passed, 4 skipped, 2 deselected. Ruff passed. 30 frontend passed and production build passed. Small, repeated or unavailable projections use a labeled circular layout. User visual acceptance remains pending.
- [Phase 14 · Similar code](docs/phases/phase-14-similar.md) — Codex. 323 backend passed, 4 skipped, 2 deselected. Ruff passed. 30 frontend passed and production build passed. Document proximity is a navigation hint. Relevance is unreviewed.
- [Phase 15 · Ranking comparison](docs/phases/phase-15-comparison.md) — Codex. 324 backend passed, 4 skipped, 2 deselected. Ruff passed. 31 frontend passed and production build passed. Stage durations share work and cannot estimate standalone latency.
- [Phase 16 · Adaptive ranking](docs/phases/phase-16-learning.md) — Codex. 326 backend passed, 4 skipped, 2 deselected. Ruff passed. 32 frontend passed and production build passed. Pilot thresholds are configurable in trainer.py. Metrics over voted examples are selection biased and provisional.
- [Phase 17 · Isolated ML demonstration](docs/phases/phase-17-demo.md) — Codex. 333 backend passed, 4 skipped, 5 deselected. Ruff passed. 34 frontend passed and production build passed. Simulated votes do not establish real retrieval gains. Manual browser acceptance and Phase 8 human review remain deferred.

- [Phase 18 · Import selection](docs/phases/phase-18-import-selection.md) — Codex. The picker API, Vite proxy, single-file capture and versioned source retrieval passed automated checks. Native dialog acceptance remains deferred.

[Run the isolated sample](docs/ml-demo.md) on Windows 11. The launcher automatically selected the working CPU environment after Windows Application Control blocked the optional CUDA DLL (WinError 4551). GPU inference remains unverified. The CPU Jina replay yielded an inconclusive candidate on six simulated validation pairs. The offline encoder produced an eligible candidate for activation and rollback.

## Phase overview

| Phase | State | Depends on | Owner |
| --- | --- | --- | --- |
| 0. Existing initial slice | Implemented; verification pending | — | Unassigned |
| 1. Verify baseline | Implemented; verification pending | 0 | Codex |
| 2. Validate pretrained embeddings | Verified complete | 1 | Codex |
| 3. Persistent storage | Verified complete | 1 | Codex |
| 4. Complete Python ingestion | Implemented, Windows scanner tested in 10A | 1; coordinate versioning with 3 | Codex |
| 5. Public Git import | Implemented, Windows archive capture tested in 10A | 3, 4 | Codex |
| 6. BM25 retrieval | Verified complete for portable retrieval | 3; use agreed chunk version | Codex |
| 7. Hybrid retrieval | Verified complete for portable retrieval | 2, 6 | Codex |
| 8. Retrieval benchmark | Measured; Phase 11 audit and provisional rescore complete | Labeling after 1; final runs after 4, 5, 7 | Codex |
| 9. Optional explanations | Implemented; live provider and quality checks scheduled in Phase 11 | Reliable retrieval and snapshot APIs | Codex |
| 10. Integration and hardening | Engineering implemented; portable checks pass; supported-host/browser acceptance pending | Required phases 1–8 | Codex |
| 10A. Native cross-platform support | Windows capture/API/development checks passed, other hosts out of scope | 10; user-requested additional increment | Codex |
| 11. Final delivery | Automated Windows delivery verified; manual desktop acceptance pending | 10; 9 if included | Codex |
| 12. Neural reranking | Implemented, injected and random-model scoring verified | 7, 10A | Codex |
| 13. Whole repository map | Implemented, projection and caching verified | 12 | Codex |
| 14. Similar code | Implemented, snapshot tests pass | 13 | Codex |
| 15. Ranking comparison | Implemented, standalone parity tested | 12, 13 | Codex |
| 16. Adaptive ranking | Implemented, synthetic training and activation tested | 15 | Codex |
| 17. Isolated demonstration | Automated Windows checks pass, browser acceptance pending | 12–16 | Codex |
| 18. Import selection | Automated checks pass, desktop acceptance pending | 10A | Codex |
| 19. Query intent classification | Automated checks pass, independent evaluation pending | 7 | Codex |
| 20. Intelligent search routing | Implemented, automatic and fixed mode parity tested | 19 | Codex |
| 21. Graph-based code understanding | Implemented, static graph and source links tested | 4, 13 | Codex |
| 22. Semantic clone candidates | Implemented, synthetic pair checks pass | 21 | Codex |
| 23. Code anomaly detection | Implemented, deterministic forest checks pass | 21 | Codex |
| 24. Evaluation dashboard | Implemented, packaged report and export verified | 8, 16, 19 | Codex |
| 25. Confidence estimation | Implemented, provisional vote estimates tested | 16 | Codex |
| 26. Active learning | Implemented, selection strategies and voting tested | 16, 25 | Codex |
| 27. Ranking explanations | Implemented, numerical parity tested | 6, 7, 12, 16 | Codex |
| 28. GraphSAGE | Implemented, held-out demonstration below baseline | 21 | Codex |
| 29. Change impact | Implemented, directed traversal tested | 21 | Codex |
| 30. Query expansion | Implemented, weighted BM25 comparison tested | 6, 7 | Codex |
| 31. Embedding adapter | Implemented, simulated validation only | 16, 26 | Codex |

### Phase 0 — Existing initial slice

- [x] Scaffold Python/FastAPI and React/TypeScript projects.
- [x] Define repository, job, code chunk, search, and source contracts.
- [x] Provide a small original Python fixture repository.
- [x] Restrict imports to a configured workspace and filter source files.
- [x] Extract Python functions and methods with stable IDs and source ranges.
- [x] Provide injectable offline and optional pretrained embedding backends.
- [x] Build an in-memory dense index and expose search/source endpoints.
- [x] Connect the frontend to indexing, search, and source previews.
- [x] Include tests, setup/API/architecture documentation, and a CI workflow.

### Phase 1 — Verify the baseline

- [x] Follow README setup in a clean Windows environment with the documented host-specific dependency constraint.
- [x] Run available-platform backend tests, Ruff, frontend tests, and production build;
  POSIX integration checks are outside Windows acceptance.
- [ ] Deferred to final delivery (user): browser fixture import → index → search
  → highlighted source.
- [x] Verify empty inputs, invalid paths, repeated imports, and indexing failures
  using controlled fixture capture. See 10A for Windows production tests.
- [x] Verify failed reindexing preserves the previous completed snapshot through
  the injected scanner.
- [x] Document the supported operating environment; defer native Windows scanning
  to a separate increment. The original POSIX-only limitation is superseded by 10A.
- [x] Resolve automated baseline failures and record the clean setup evidence in Phase 11.

Report: [Phase 1 — Baseline verification](docs/phases/phase-01-baseline.md).
Available-platform checks pass after scanner modularization, explicit platform
errors, and frontend dependency patches. Supported-platform setup remains pending.
Manual browser acceptance is deferred to final delivery and owned by the user;
continue feature increments without waiting for it. Do not label pending checks
as successfully verified.

Acceptance: a fresh developer reproduces the fixture demo, all required checks
pass, and supported-platform limitations are explicit.

### Phase 2 — Validate pretrained semantic embeddings

- [x] Run the opt-in Jina smoke tests, including actual model/API integration.
- [x] Verify pinned revision, prompts, dimensions, normalization, and batching.
- [x] Measure model download size, memory, fixture indexing throughput, and query latency.
- [x] Try behavioral queries whose wording differs from source identifiers.
- [x] Check initialization, inference, OOM, and query failure behavior.
- [x] Document model license, dependencies, hardware, and reproducible setup.
- [x] Assess fallback need: Jina fits the available host for the fixture; no smaller
  model was needed or evaluated in this phase.
- [x] Keep ordinary tests independent of model downloads.

Report: [Phase 2 — Pretrained embeddings](docs/phases/phase-02-embeddings.md).
Jina CPU inference and offline cached operation are verified. Five authored probe
queries ranked their expected symbol first; this is feasibility evidence, not the
held-out benchmark or a production-scale performance claim. Default remains offline.

Acceptance: at least one pretrained backend works locally with recorded resource
requirements. Retrieval quality claims wait for Phase 8 measurements.

### Phase 3 — Add persistent storage

- [x] Add SQLite storage for repositories, versions, files, chunks, and jobs.
- [x] Persist captured source and complete embedding/chunking configuration.
- [x] Add Qdrant vectors filtered by repository and index version.
- [x] Define storage initialization and configuration.
- [x] Restore repositories and active indexes after restart.
- [x] Mark interrupted jobs explicitly on startup.
- [x] Activate only fully completed versions; preserve the previous active version
  on failure across both metadata and vector storage.
- [x] Define cleanup for failed and obsolete index versions.
- [x] Test restart recovery, version isolation, and interrupted indexing.
- [x] Update setup, architecture, and API documentation as needed.

Report: [Phase 3 — Persistent storage](docs/phases/phase-03-storage.md).
Verified with actual SQLite/Qdrant, abrupt process exits, publication failures,
and real cached Jina search across restart. Ranking remains bounded in-memory
cosine; Qdrant provides durable, isolated version storage. Browser and POSIX
scanner acceptance remain separately tracked.

Acceptance: import/index, restart the backend, then search and open the same source
successfully. Interrupted work never exposes a partial index.

### Phase 4 — Complete Python ingestion and chunking

Work in small resumable increments because the user has limited tokens. Complete
only the selected task per request, run its relevant checks, write its task report,
update this checklist, and stop at that checkpoint. Do not continue automatically
into the next task. Each report must record implementation, tests, limitations,
and the next task so a later chat can resume without reconstructing the work.
On 2026-11-28 the user authorized finishing all remaining Phase 4 tasks together;
tasks 4.6–4.8 were completed as one batch. Phase 5 remains a separate increment.

- [x] **4.1 — Standalone class chunks.** Add class extraction alongside existing
  methods; cover decorators, nested classes, source ranges, and stable IDs.
- [x] **4.2 — Module-level chunks.** Capture useful top-level statements outside
  definitions; define contiguous block boundaries and deterministic identities.
- [x] **4.3 — Long-definition splitting.** Add bounded contiguous subchunks with
  shared symbol IDs, including oversized module statements; define oversized-line
  behavior and verify source coverage.
- [x] **4.4 — Embedding context.** Add bounded signature/import/parent context to
  embedding text while keeping displayed source exact and original.
- [x] **4.5 — Parser diagnostics.** Report recoverable syntax errors and omitted
  definitions while retaining valid chunks from the same file.
- [x] **4.6 — Scanner diagnostics and reporting.** Record skipped-file reasons;
  persist and expose bounded indexing diagnostics, updating API docs and frontend
  types together if contracts change.
- [x] **4.7 — Overlap and result grouping.** Prevent subchunks of the same symbol
  from crowding search results; define class/method overlap behavior and reuse
  grouping rules in later retrieval work.
- [x] **4.8 — Integration checkpoint.** Verify the combined chunking flow,
  reindex/restart consistency, diagnostics, and regression fixtures; finish the
  Phase 4 report and acceptance checklist.

For every task, preserve the Section 6 schema, one-based inclusive source ranges,
and exact captured snippets. Bump chunking/configuration versions whenever behavior
changes rather than postponing versioning to task 4.8. Include focused tests and
the README checks in each implementation handoff. Keep model downloads opt-in.
Manual browser acceptance remains deferred to the user.

Use `docs/phases/phase-04-<task>-<topic>.md` for completed or partial task reports.
Tasks 4.1–4.8 are implemented and available-platform automated checks pass.
No Phase 4 feature tasks remain. Clean Windows setup and user browser
acceptance remain pending verification.
Phase 5 implementation is now also complete; see its report below.
Checkpoint report: [Task 4.1 — Classes](docs/phases/phase-04-01-classes.md).
Checkpoint report: [Task 4.2 — Modules](docs/phases/phase-04-02-modules.md).
Checkpoint report: [Task 4.3 — Splitting](docs/phases/phase-04-03-splitting.md).
Checkpoint report: [Task 4.4 — Context](docs/phases/phase-04-04-context.md).
Checkpoint report: [Task 4.5 — Parser diagnostics](docs/phases/phase-04-05-diagnostics.md).
Checkpoint report: [Task 4.6 — Reporting](docs/phases/phase-04-06-reporting.md).
Checkpoint report: [Task 4.7 — Grouping](docs/phases/phase-04-07-grouping.md).
Checkpoint report: [Task 4.8 — Integration](docs/phases/phase-04-08-integration.md).

Acceptance: representative Python files produce useful, correctly located chunks;
users can understand source omissions from indexing diagnostics.

Phase 4 acceptance checklist:

- [x] Classes, modules, long symbols, bounded context, and parser omissions have
  focused automated coverage with exact one-based inclusive source ranges.
- [x] Saved scan/parser reports distinguish completed snapshots from attempts,
  unavailable from clean data, and capped samples from aggregate counts.
- [x] Grouped hits preserve winning fragment scores/snippets and backfill symbols.
- [x] Mixed-source import → diagnostics → grouped search → source → reindex → restart
  passes through HTTP with controlled capture and real SQLite/Qdrant.
- [x] Failure, interrupted-job recovery, schema migration, report retention, and
  concurrent reads of completed snapshots have portable automated coverage.
- [x] README checks and cache-only real Jina regression pass; API/storage/frontend
  contracts and task reports are updated.
- POSIX scanner checks are outside Windows 11 acceptance.
- [ ] User performs deferred browser acceptance after goal features are ready.

### Phase 5 — Add public Git imports

- [x] Accept validated public HTTPS URLs from supported hosting domains (GitHub only).
- [x] Enforce clone time/size limits and prevent private/internal network access.
- [x] Prevent hooks and imported repository code from running.
- [x] Resolve and record the exact commit SHA; capture source from that version.
- [x] Report clone/index progress and actionable failure states.
- [x] Test invalid URLs, unsupported hosts, missing repositories, timeouts, size
  limits, and repeat imports.
- [x] Add frontend import controls for local folders and public Git URLs.
- [x] Add commit-pinned source links where supported.

Report: [Phase 5 — Public GitHub imports](docs/phases/phase-05-public-git.md).
Uses bounded source archives rather than a Git working-copy clone: default-branch
commit resolution, public-DNS/TLS pinning, strict redirect/path handling, safe
workspace materialization, Git blob verification, and existing scanner/publication.
No new Section 6 response fields or storage migration are needed.

Portable API/storage tests and live anonymous acquisition pass. Nine POSIX checks
(including the new production archive-to-scanner case) remain skipped on Windows;
the normal suite additionally skips two opt-in live-network cases, which passed
separately when enabled. User browser acceptance stays deferred. A hard termination
can leave ignored staging folders; recovery never activates them. Other hosts,
private repos, custom refs, submodule fetching, and automatic staging-orphan cleanup
remain outside this increment. Phase 6 is now also implemented; see below.

Acceptance: a supported public Python repository imports through the UI, is
searchable, and every result maps to its recorded commit and captured source.

### Phase 6 — Add BM25 lexical retrieval

- [x] Define tokenization for Python identifiers, paths, and natural language.
- [x] Build BM25 over the same chunks used by dense retrieval.
- [x] Persist the lexical index or rebuild it deterministically from stored chunks.
- [x] Implement `mode: "lexical"` with repository/version filtering.
- [x] Preserve the shared result schema and source references.
- [x] Test exact symbols, rare identifiers, empty matches, and deterministic ties.

Report: [Phase 6 — BM25 lexical retrieval](docs/phases/phase-06-lexical.md).
Policy `python-bm25-v1` scores the existing captured `embedding_text` with fixed
`k1=1.5`, `b=0.75`, positive log IDF, and shared grouping. Every new/restored snapshot
rebuilds immutable lexical statistics before it can be served. No reimport or
storage/chunking migration is needed. Lexical queries bypass query encoding and
continue when saved encoder settings differ. Dense validation remains unchanged.

The UI now provides Dense / BM25 lexical selection and selected-mode latency;
changing modes clears stale results/previews. Hybrid was added in Phase 7 below. Portable
formula/tokenization/API/restart/failure/source tests pass, including public-import
commit metadata. User browser acceptance remains pending.

Acceptance: lexical mode returns real BM25 rankings over the same corpus/version
as dense mode.

### Phase 7 — Add hybrid retrieval and mode selection

- [x] Retrieve configurable candidate sets from dense and BM25 search.
- [x] Combine rankings with reciprocal rank fusion (RRF).
- [x] Deduplicate chunks and group results by stable symbol ID.
- [x] Define deterministic ties and top-K behavior.
- [x] Implement `mode: "hybrid"` and test repository/version isolation.
- [x] Add dense / lexical / hybrid controls to the frontend.
- [x] Show selected mode and query latency; document score interpretation.

Report: [Phase 7 — Hybrid RRF retrieval](docs/phases/phase-07-hybrid.md).
Policy `chunk-rrf-v1` combines bounded **ungrouped** candidate ranks, then applies
shared symbol/range grouping and final top-K. Default windows are 50 per method,
with configurable RRF k=60. Validated server environment settings control policy;
no request/response fields, chunking versions, or storage schemas changed.

All three UI modes are available with mode/latency/score descriptions. Portable
arithmetic, scope/content, candidate-limit, lifecycle/source, and concurrent-snapshot
tests pass. Controlled public-import and cached real Jina hybrid/restart checks
also pass. Hybrid errors do not silently change modes; lexical remains independently
usable. User browser acceptance remains pending.
No retrieval-quality improvement is claimed before measurement. Next feature
increment: **Phase 8 — retrieval benchmark**.

Acceptance: all three modes work through the UI and open correct indexed source;
duplicate subchunks do not crowd out other relevant symbols.

### Phase 8 — Build and run the retrieval benchmark

- [x] Select 3 public Python repositories at fixed commit SHAs: itsdangerous, schedule,
  and MarkupSafe; capture 31 files / 556 chunks / 513 symbols.
- [x] Write draft queries/labels alongside tooling, before query retrieval; freeze
  60 source-linked records as requested by the user.
- [x] Audit the 60 queries against captured source and rescore with draft labels
  for Phase 11 delivery. The proposal's independent human-verification target remains unmet.
- [x] Cover behavioral, conceptual, exact-symbol, configuration, and navigation tasks
  with 12 draft queries per category and 20 per repository.
- [x] Draft exact symbol/range evidence with graded multiple-answer judgments.
- [x] Flag overloaded symbols and split overlap. Add the missing supporting
  weekday helper found in the source pass. All 60 records remain drafts.
- [x] Separate 18 development / 42 intended test queries before retrieval. No
  hyperparameter tuning used test results; final held-out acceptance awaits review.
- [x] Add reproducible corpus preparation/indexing, retrieval, review, and metric CLI.
- [x] Run BM25, pretrained Jina dense, and hybrid on identical chunks and draft labels.
- [x] Report provisional Recall@5, MRR@10, nDCG@10 with per-query/split/repo/category
  breakdowns; default evaluation refuses unreviewed labels.
- [x] Measure warm indexing, document throughput, closed-store bytes, and warm query
  p50/p95 latency; preserve samples, hardware and measurement scope.
- [x] Save corpus/model/policy/source fingerprints, queries, predictions, results,
  hardware, and failure cases without committing source snapshots or model weights.
- [x] Document one full reproduction procedure and regenerate the saved comparison
  table byte-for-byte without inference.

Report: [Phase 8 — Benchmark](docs/phases/phase-08-benchmark.md).
Procedure/data: [experiments](experiments/README.md).
Review packet: [60 draft judgments](experiments/review.md).
Measured output: [provisional comparison](experiments/results/provisional-jina/evaluation/comparison.md).

Engineering and a real cached-Jina run are finished. The user selected **60 queries
across 3 repositories**, then chose **“Review later; keep results provisional.”**
The 60 labels remain draft with no human approval. Reported quality numbers are
diagnostic measurements, not a final human-verified benchmark or improvement claim.
Source capture uses a separate validated-private-archive adapter on Windows and
does not certify production POSIX scanning. Model downloads remain opt-in.

Verification: 246 ordinary backend passes (11 skips: 9 POSIX + 2 opt-in network),
2 cached pretrained regressions, Ruff, 18 frontend tests/build. All 556 chunks were
encoded with the pinned Jina model; 180 query/mode records have 540 timing samples.
Phase 11 completed the [automated audit and rescore](experiments/README.md#phase-11-source-audit-and-rescore).

Acceptance: another developer can reproduce the reported metrics. No improvement
claims are made without measurements.

### Phase 9 — Optional source-grounded explanations

Engineering is implemented without requiring an API key. Default configuration
keeps explanations disabled; an installed local Ollama model can be configured
later. Live-model and human-quality verification can remain pending without
blocking the required search release or subsequent engineering phases.

- [x] Define a provider-neutral LLM adapter and explicit source-transmission settings.
- [x] Assemble bounded context from retrieved chunks of one indexed snapshot.
- [x] Treat code/comments as untrusted data in model instructions.
- [x] Implement `/api/ask` and validate citations against provided source ranges.
- [x] Handle insufficient evidence, invalid citations, disabled configuration,
  and provider failures.
- [x] Add an explanation panel with source-preview navigation.
- [x] Keep search fully usable without an LLM key.
- [ ] Verify actual local provider/model compatibility and record live generation evidence
  in **Phase 11**, explicitly deferred by the user. This does not block Phase 10.
- [ ] Evaluate groundedness and citation validity on a reviewed example set after
  system integration, respecting the user's human-review deferral.

Report: [Phase 9 — Explanations](docs/phases/phase-09-explanations.md).
Setup and limits: [optional explanations](docs/explanations.md).
Automated coverage includes all retrieval modes, citation/quote validation, disabled
and transport failures, bounded context, and concurrent snapshot publication.
Passing test providers do not establish real model compatibility or semantic truth.
Phase 10 engineering is now implemented; live API/model and human quality checks
remain final-delivery acceptance work in Phase 11.

Acceptance: explanations reference real indexed evidence and disabled/unavailable
RAG is handled clearly. If deferred, record that decision in the release notes.

### Phase 10 — Integration, hardening, and polish

- [x] Test repeated imports, restart recovery, failed reindexing, and searches
  during indexing.
- [x] Recheck path safety, repository/version isolation, and resource limits;
  enforce a 64 KiB JSON intake limit and validate source/chunk agreement at stage/restore.
- [x] Improve loading, empty, error, stale-result, and indexing diagnostic states.
- [x] Implement keyboard-accessible source scrolling, focus/return-focus, and Escape
  close; automated markup checks pass. Actual keyboard/browser acceptance stays Phase 11.
- [x] Add meaningful end-to-end API lifecycle coverage for the supported user journey;
  portable and native Windows production capture passed.
- [x] Keep backend/frontend checks configured in CI, including new lifecycle tests,
  explicit offline/disabled providers, and strict marker validation. Local checks pass.
- [x] Review measured bottlenecks and document operational limits. Phase 8 timings
  identify query encoding as the dominant cost; no ranking optimization is justified
  by this small corpus. Further model/performance tuning stays a separate increment.
- [x] Decide explicitly whether optional reranking/chunking ablations fit the scope;
  defer them if required work remains.

Report: [Phase 10 — Integration and hardening](docs/phases/phase-10-hardening.md).
Operations and acceptance: [integration guide](docs/integration.md).
New checks cover the integrated import → compare all modes → source → unchanged
import → concurrent failed reindex → replacement → stale rejection → restart flow,
source corruption, quotas, and body limits. Frontend tests cover late success/error,
closed/stale previews, terminal jobs, polling cancellation/outages, and resume.
Reranking was deferred to the separate Phase 12 increment. Alternate chunking remains deferred.
No new retrieval-quality claim or benchmark retuning is made.

- [x] Verify native Windows production capture without WSL (10A).

Acceptance: required workflows behave predictably through normal use and tested
failure cases; no known critical correctness issues remain.

### Increment 10A — Native cross-platform support

Requested after Phase 10: run and develop the same source on Windows, Linux, and
macOS without requiring WSL on Windows. No original phases are renumbered.

- [x] Separate shared capture policy from platform-specific filesystem access.
- [x] Add read-only Windows directory enumeration, parent-relative child opens,
  reparse/junction/alias guards, bounded reads, and matching diagnostics.
- [x] Run real native Windows import/search/source/reindex/restart journeys rather
  than bypassing production scanning with test-only capture.
- [x] Verify deterministic path-replacement races, Unicode/CRLF source, hidden files,
  decoding/byte/file/depth limits, permission-error handling, and handle cleanup.
- [x] Add `dev.py` setup/doctor/reload/frontend/check entry points, native environment
  and data-directory defaults, and same-source/per-OS dependency guidance.
- [x] Configure backend/frontend CI for Windows, Ubuntu, and macOS; keep schema,
  source ranges, storage format, and existing retrieval policy unchanged.
- Linux/macOS CI execution and clean setup are outside this delivery.

Report: [10A — Cross-platform support](docs/phases/phase-10a-cross-platform.md).
Guide: [native development](docs/cross-platform-development.md).
Current evidence: 314 backend passes, 4 skips, 2 deselected; 29 frontend passes/build;
backend/helper lint and the existing-environment development check command pass.
No model download, live explanation call, browser acceptance, or OS installation
was performed. Remaining final-delivery gates remain in Phase 11.

### Phase 11 — Final delivery

[Delivery report and demo](docs/delivery.md) · [Verification](docs/phases/phase-11-delivery.md) · Codex · 2026-12-27

- [x] Check that the selected Python environment can start and load core
  dependencies. Detect missing frontend tools and document Windows recovery.
- [x] Test project ignore rules and check the tracked file list in CI.
  Local verification found zero tracked paths matching the project rules.
- [ ] Perform the live explanation-provider API/model check deferred by the user:
  verify an explicitly configured service/model, source permission, valid citations,
  provider errors, and abstention. Record the actual model/settings and evidence.
  With no configured model, keep explanations disabled and report this check pending.
- [x] Verify the full automated suite and fixture lifecycle on Windows 11 during
  clean setup with a permitted gRPC wheel.
- [x] Complete the automated benchmark audit, correct missing evidence and
  regenerate the provisional metrics and dashboard from the saved predictions.
- [x] Verify the fixture workflow and loading/error states with headless Chrome.
- [ ] User performs deferred manual browser acceptance after goal features are
  implemented, including the fixture workflow and visible loading/error states.
- [x] Verify clean Windows onboarding and document the Application Control recovery.
- [x] Finalize setup, configuration, architecture, API, security, and evaluation docs.
- [x] Provide a repeatable import → index → compare modes → open source demo.
- [x] Verify the disabled explanation state in the demo.
- [x] Publish benchmark methodology, provisional measurements, and known limitations in the repository.
- [x] Prepare the final report, presentation outline and available team work attribution.
- [x] Confirm secrets, model weights, imported repositories, and runtime databases
  are excluded from version control.

Acceptance: a new developer can run the app, reproduce the demo, and regenerate
the evaluation using documented steps.

## Team workstreams

| Workstream | Primary responsibilities |
| --- | --- |
| ML / Search | Embedding validation, BM25, RRF, benchmark execution |
| Backend / Ingestion | Persistence, chunking, Git import, jobs, snapshot consistency |
| Frontend / RAG | Import/search controls, progress/errors, source navigation, optional explanations |
| Shared | Query labels, integration reviews, acceptance tests, final documentation |

## Verification commands

From `backend/`, with the dev environment active:

```sh
python -m pytest -m 'not pretrained'
ruff check .
```

From `frontend/`:

```sh
npm test
npm run build
```

Only when model testing is intentionally enabled, from `backend/` with model
dependencies installed (may download weights):

```sh
NCE_TEST_PRETRAINED=1 python -m pytest -m pretrained
```

## Work log

| Date | Increment | Change / evidence | Verification | Next action |
| --- | --- | --- | --- | --- |
| 2026-11-29 | Roadmap baseline | Reviewed proposal, docs, backend, frontend, and test source; recorded implementation state | Code inspection; runtime verification pending | Phase 1: verify the existing slice |
| 2026-11-29 | Tracking document | Added this roadmap and linked it from README | Required checks attempted: Python lacks pytest; Ruff and npm are unavailable on PATH. Tests/build did not run. | Set up documented dev dependencies in a supported environment, then rerun Phase 1 checks |
| 2026-11-29 | Phase 1 baseline work — Codex | Added scanner injection, actionable Windows errors, empty/failure coverage, CI platform matrix, patched frontend dependencies, and phase report | Backend: 9 passed, 4 POSIX skips, 1 pretrained deselected; Ruff passed; frontend: 3 passed and build passed; npm audit summary: zero vulnerabilities | Run production integrations and browser demo on Linux/macOS or WSL; record evidence before completing Phase 1 |
| 2026-11-29 | Acceptance scheduling — user decision | Deferred manual browser acceptance to final delivery; user will perform it after goal features are implemented | Documentation update only; no new verification claimed. POSIX integration checks remain pending | Continue with Phase 2; retain automated checks and final acceptance tasks |
| 2026-11-29 | Phase 2 — Codex | Validated pinned Jina on CPU; added model injection, vector checks/OOM handling, measurement CLI, tested dependency constraints, raw results, and report | Ordinary backend: 21 passed, 5 POSIX skips; pretrained: 2 passed; Ruff, pip check, 3 frontend tests, build passed. Empty-cache and cached/offline measurements saved | Phase 3: persistent storage; Phase 1 POSIX verification and user browser acceptance remain separately tracked |
| 2026-11-29 | Phase 3 — Codex | Added modular SQLite metadata and isolated local Qdrant stores, durable publication/recovery, config guards, cleanup/retention, docs, and 20 persistence cases | Ordinary backend: 41 passed, 5 POSIX skips; pretrained: 2 passed including restart; Ruff/pip check passed; frontend: 5 passed and build passed | Phase 4: complete Python ingestion/chunking; retain separate POSIX and user browser acceptance gates |
| 2026-11-28 | Task 4.1 — Codex | Added standalone class chunks, class ID namespace, chunking-version bump, regression/reindex tests, and checkpoint report | Ordinary backend: 45 passed, 5 POSIX skips; pretrained: 2 passed; Ruff passed; frontend: 5 passed and build passed | Stop here; next selected work unit is 4.2, module-level chunks |
| 2026-11-28 | Task 4.2 — Codex | Added bounded contiguous module chunks, isolated IDs, v3 chunking, boundary/budget tests, and module reindex/restart coverage | Ordinary backend: 53 passed, 5 POSIX skips; pretrained: 2 passed; Ruff passed; frontend: 5 passed and build passed | Stop here; next work unit is 4.3, bounded splitting |
| 2026-11-28 | Task 4.3 — Codex | Added shared physical-line splitting, v4 subchunks, oversized-line policy, coverage tests, and long-symbol reindex/restart checks | Ordinary backend: 64 passed, 5 POSIX skips; pretrained: 2 passed; Ruff passed; frontend: 5 passed and build passed | Stop here; next work unit is 4.4, bounded embedding context |
| 2026-11-28 | Task 4.4 — Codex | Added independent bounded context formatter, signature/parent/import extraction, v5 representation, and context reindex/storage coverage | Ordinary backend: 71 passed, 5 POSIX skips; pretrained: 2 passed; Ruff passed; frontend: 5 passed and build passed | Stop here; next work unit is 4.5, parser diagnostics |
| 2026-11-28 | Task 4.5 — Codex | Added typed/capped parser findings, error/omission classification, job-wide safe summaries, v6 versioning, and recovery/report tests | Ordinary backend: 82 passed, 5 POSIX skips; pretrained: 2 passed; Ruff passed; frontend: 5 passed and build passed | Stop here; next work unit is 4.6, scanner diagnostics plus persistent/API reporting |
| 2026-11-28 | Tasks 4.6–4.8 — Codex | Finished the remaining Phase 4 batch as requested: bounded scanner reports, SQLite v2 migration and snapshot/attempt diagnostics, matching HTTP/TypeScript/UI, shared symbol/range grouping, integrated regression cases, and three task reports | Ordinary backend: 110 passed, 8 POSIX skips, 2 deselected; cached/offline pretrained: 2 passed; Ruff passed; frontend: 9 passed and build passed | Phase 4 feature work finished. Next feature increment: Phase 5. POSIX setup/scanner verification and deferred user browser acceptance remain pending |
| 2026-11-29 | Phase 5 — Codex | Added modular anonymous GitHub commit/archive/tree import, public-DNS address pinning, time/byte/path limits, Git blob consistency, clone progress, cached/restart/failure handling, import selector, commit links, and phase/operations docs | Backend: 182 passed, 11 skipped (9 POSIX + 2 opt-in network), 2 deselected; live GitHub: 2 passed; cached/offline pretrained: 2 passed; Ruff passed; frontend: 13 passed and build passed | Phase 5 implementation finished. Next feature work: Phase 6 BM25. POSIX production scanning and deferred user browser acceptance remain pending |
| 2026-11-29 | Phase 6 — Codex | Added versioned code/query tokenization, exact BM25/postings over saved chunks, deterministic per-snapshot rebuild, lexical dispatch without query encoding, shared result mapping, Dense/BM25 controls, latency, lifecycle/source coverage, and report | Backend: 200 passed, 11 skipped (9 POSIX + 2 opt-in network), 2 deselected; cached/offline pretrained: 2 passed; Ruff passed; frontend: 16 passed and build passed | Phase 6 implementation and portable verification finished. Next feature work: Phase 7 hybrid RRF; retain separate POSIX/browser acceptance gates |
| 2026-11-29 | Phase 7 — Codex | Added ungrouped candidate interfaces, configurable equal-weight chunk RRF, scope/content validation, shared final grouping, hybrid dispatch/UI, configuration and concurrent snapshot tests, real-model/Git restoration coverage, and report | Backend: 228 passed, 11 skipped (9 POSIX + 2 opt-in network), 2 deselected; cached/offline pretrained: 2 passed including hybrid/restart; Ruff passed; frontend: 18 passed and build passed | Phase 7 implementation and portable verification finished. Next feature work: Phase 8 benchmark; retain separate POSIX/browser acceptance gates |
| 2026-11-29 | Phase 8 — Codex | Added pinned three-repository benchmark, 60 resolved draft queries, source-linked review packet, production indexing/capture replay, metric/review/integrity tooling, real Jina/BM25/RRF predictions/timings, failure analysis, reproduction docs, and timer-event classification fix | Backend: 246 passed, 11 skipped, 2 deselected; benchmark tests: 18 passed; cached pretrained: 2 passed; Ruff passed; frontend: 18 passed and build passed. Prepared/indexed 556 chunks; measured 60×3×3 retrieval timings; table regeneration identical | Benchmark engineering/provisional run finished. Human review explicitly deferred by user; keep all labels/results provisional. Optional explanations and integration/delivery remain later increments |
| 2026-11-29 | Review scheduling — user decision | Moved benchmark human review to Phase 11 after the system is built and integrated; added a persistent development instruction and final acceptance task | Documentation change; labels/results remain draft/provisional. Backend: 246 passed, 11 skipped, 2 deselected; Ruff passed; frontend: 18 passed and build passed | Continue subsequent development phases without waiting for human review |
| 2026-11-29 | Phase 9 — Codex | Added disabled-by-default explanation configuration, provider-neutral protocol, optional keyless loopback Ollama adapter, bounded snapshot context, strict claims/quote/citation validation, capability/ask API, and escaped explanation/source panel; setup/API/architecture/phase docs updated | Backend: 267 passed, 11 skipped, 2 deselected; explanation tests: 21 passed; cached/offline pretrained: 2 passed; Ruff passed; frontend: 21 passed and build passed. No generative model contacted/downloaded | Engineering implemented. Next: Phase 10 integration/hardening. Live LLM compatibility and human answer review remain pending; no API key needed to continue |
| 2026-11-29 | Phase 10 — Codex | Added request-owned search/source state, resumable/cancellable polling, repository recovery/background searches, shared keyboard source previews, 64 KiB JSON intake, stage/restore source integrity, integrated lifecycle/corruption/quota coverage, CI provider guards, and operations/phase docs | Backend: 282 passed, 12 skipped, 2 deselected; new integration cases: 15 passed/1 POSIX skip; cached/offline pretrained: 2 passed; Ruff passed; frontend: 29 passed and build passed; links/whitespace passed | Phase 10 engineering implemented. Next: Phase 11 final acceptance. User explicitly moved live explanation API/model checks to Phase 11; POSIX/remote CI, browser, and human reviews remain pending |
| 2026-11-29 | Increment 10A — Codex | Added shared capture policy and native Windows parent-relative handle scanning with junction/reparse/race protections; enabled production API/archive/lifecycle checks on Windows; added cross-platform setup/reload/check helper and three-OS backend/frontend CI; updated current operating guidance and phase report | Windows: 314 backend passes, 4 skips, 2 deselected; focused native/integration: 138 passes, 2 POSIX skips; development helper check, backend/helper lint, 29 frontend tests and build pass; links/whitespace pass. No WSL or new installation required for verification | Native Windows implementation verified. Phase 11 retains Linux/macOS/remote CI execution, clean onboarding, user browser acceptance, human review and live explanation-provider checks |

| 2026-12-04 | Commit preparation — Codex | Prepared accumulated implementation and phase reports for version control; no feature changes | Frontend: 29 tests and build passed; backend/helper Ruff passed. Full backend checks attempted but Windows Application Control blocked Python/gRPC native dependencies, including outside the sandbox; 11 collection errors in the usable Python environment | Rerun backend checks on a host permitting its dependencies; retain Phase 11 acceptance tasks |

| 2026-12-19 | Windows 11 scope and benchmark review preparation — Codex | Excluded Linux/macOS from final acceptance at user request. Added review walkthrough. All 60 decisions still draft. | Windows 11 README checks passed outside sandbox with existing phase1-backend environment. 314 backend passed, 4 skipped, 2 deselected, Ruff passed, 29 frontend passed and build passed. | Clean Windows onboarding, user browser checks, human review and optional live provider verification remain open. |

| 2026-12-24 | Phase 18 — Codex | Added native workspace selection, single-file jobs and visible GitHub link entry. See [report](docs/phases/phase-18-import-selection.md). | Windows `python dev.py --env .local/phase1-backend check` passed outside sandbox. Backend 342 passed, 4 skipped, 5 deselected. Both lint checks, 35 frontend tests, build and injected proxy check passed. | User desktop acceptance deferred. Measure first-search latency separately. |

| 2026-12-25 | Phase 19 — Codex | Added local TF-IDF and logistic regression query classification, API and results summary. [Report](docs/phases/phase-19-query-intent.md). | Windows 11 `python dev.py --env .local/phase1-backend check` passed. Backend 353 passed, 4 skipped, 5 deselected. Lint, 37 UI tests, production build and wheel model inclusion passed. | Provisional 84% accuracy on 50 authored examples. Manual acceptance and independent evaluation pending. |

| 2026-12-25 | Phase 20 — Codex | [Auto routing](docs/phases/phase-20-routing.md) | Five routing tests passed. Combined run below. | Independent retrieval evaluation pending. |
| 2026-12-25 | Phase 21 — Codex | [Graph](docs/phases/phase-21-graph.md) | Versioned relationship and traversal checks passed. | Dynamic resolution limited. |
| 2026-12-25 | Phase 22 — Codex | [Clones](docs/phases/phase-22-clones.md) | Pair training, source review controls and regression checks passed. | Independent pair judgments pending. |
| 2026-12-25 | Phase 23 — Codex | [Anomalies](docs/phases/phase-23-anomalies.md) | Combined Windows 11 `python dev.py --env .local/phase1-backend check` passed. 365 backend passed, 4 skipped, 5 deselected. Both lint checks, all 42 UI tests and production build passed. | Quality review and manual acceptance pending. |

| 2026-12-25 | Phase 24 — Codex | [Evaluation](docs/phases/phase-24-evaluation.md) | Report regeneration and wheel inclusion verified. Export field checks passed. | Judgments provisional. |
| 2026-12-25 | Phase 25 — Codex | [Confidence](docs/phases/phase-25-confidence.md) | Scoped data, group exclusion, readiness and withholding tested. | Feedback selection bias. |
| 2026-12-25 | Phase 26 — Codex | [Active learning](docs/phases/phase-26-active-learning.md) | Three review priorities and explicit vote updates verified. | Independent efficacy study pending. |
| 2026-12-25 | Phase 27 — Codex | [Ranking explanations](docs/phases/phase-27-explainability.md) | Combined Windows 11 `python dev.py --env .local/phase1-backend check` passed. 375 backend passed, 4 skipped, 5 deselected. Both lint checks, 46 frontend tests and production build passed. | Manual acceptance and human review remain deferred. |

| 2026-12-25 | Phase 28 — Codex | [GraphSAGE](docs/phases/phase-28-graphsage.md) | Mean aggregation, negative sampling, held-out links and isolated seeds tested. | Lower offline demo agreement than baseline. |
| 2026-12-25 | Phase 29 — Codex | [Impact](docs/phases/phase-29-impact.md) | Cycles, depth, direction, scenarios and snapshot checks passed. | No observed failure labels. |
| 2026-12-25 | Phase 30 — Codex | [Expansion](docs/phases/phase-30-expansion.md) | Term limits, fallback and baseline parity verified. | Topic drift and quality unreviewed. |
| 2026-12-25 | Phase 31 — Codex | [Adapter](docs/phases/phase-31-adapter.md) | Windows 11 `python dev.py --env .local/phase1-backend check` passed. 386 backend passed, 4 skipped, 5 deselected. Ruff, 51 frontend tests and build passed. All 19 focused tests passed. | Human and browser acceptance remain pending. |
| 2026-12-26 | Phase 11 maintenance — Codex | [Diagnostics and Git hygiene](docs/phases/phase-11-delivery.md) | Windows 11 `python dev.py --env .local/phase1-backend check` passed. Backend 395 passed, 4 skipped, 5 deselected. Both Ruff checks, 51 frontend tests and build passed. Git check accepted a clean fixture and rejected forced additions. | Verify a clean Windows setup. Browser, provider and human review remain pending. |
| 2026-12-27 | Phase 11 delivery — Codex | [Final report](docs/delivery.md), Vite patch, automated source audit and provisional rescore | Clean Windows setup passed with approved gRPC. 396 backend passed, 4 skipped, 5 deselected. Ruff, 51 frontend tests, build, headless Chrome, and both live GitHub tests passed. | Physical Windows picker interaction and optional model evaluation remain open. |
| 2026-12-27 | Phase 21 maintenance — Codex | [Fixed a shared loop-analysis crash](docs/phases/phase-21-graph.md) in Graph, Clones, Anomalies, Learned Graph and Change Impact. | Both regression cases reproduced HTTP 500 before the fix. All five endpoints returned HTTP 200 on four restored snapshots. README checks passed with 398 backend tests, 4 skips, 5 deselections, both Ruff checks, 51 frontend tests and the build. | Manual browser acceptance remains deferred. |

For each future entry, record the owner, related commit/PR, commands and actual
outcomes, acceptance evidence, blockers, and the next unchecked task. Update phase
states and checkboxes in the same increment as the work they describe.
