# Architecture

```mermaid
flowchart LR
    UI[React UI] --> API[FastAPI]
    API --> Job[Single indexing worker]
    Job --> Scan[Read allowed Python files]
    Scan --> Parse[Tree-sitter definitions]
    Parse --> Encode[Embed documents]
    Encode --> Stage[Stage isolated Qdrant version]
    Stage --> Metadata[Commit SQLite snapshot and active pointer]
    Metadata --> Store[Active snapshots in memory]
    Metadata --> Restore[Restore captured files and vectors on startup]
    Stage --> Restore
    Restore --> Store
    API --> Query[Embed query]
    Query --> Store
    Store --> Results[Rank and group symbols; serve captured source]
    Scan --> Reports[Bounded scan and parser reports]
    Parse --> Reports
    Reports --> Metadata
    Reports --> Attempts[Persist attempt diagnostics]
```

A local import reads Python files into memory and derives a source revision
from that captured manifest. Tree-sitter extracts top-level functions, standalone
classes, nested classes, and methods, including decorators and async methods.
Class chunks contain the complete contiguous definition, including decorators
and method bodies; methods also remain separate searchable chunks. Classes have
their own ID namespace so adding class chunks preserves existing callable IDs.
The current chunking version is `python-definitions-v7-reports`. Oversized logical
symbols emit bounded `subchunk` fragments sharing a symbol ID. Retrieval selects
the best fragment per symbol after scoring all fragments.
It skips invalid definitions while retaining valid definitions it can
recover. Each chunk keeps its original source lines, content hash, and
separate embedding text. Symbol IDs use the repository, relative path,
qualified name, and duplicate ordinal. Chunk IDs add the index version. The
version also includes the chunking rules and embedding configuration.

Module chunks group valid adjacent top-level statements outside direct function,
class, and decorated definitions. Blank/comment-only gaps and definitions separate
groups. Groups preserve full physical source lines and are limited to 80 lines and
4,096 UTF-8 source bytes. Oversized individual statements pass to the shared
splitter instead of being omitted. Module symbols use `<module>:N` names with a separate
file/block-ordinal ID namespace. Adding module blocks does not alter callable or
class symbol IDs. Module code is parsed as data and never executed.

`ingestion/splitting.py` owns model-independent line/UTF-8 budgets and exact source
slicing for functions, methods, classes, and modules. Fragments contain whole
physical lines, at most 80 lines and 4,096 source bytes each. A physical line larger
than the byte budget is omitted, closing the preceding fragment and resuming after
the gap. No snippet spans an omitted line. Split/partial symbols use `subchunk`,
one shared symbol ID, and distinct part-indexed chunk IDs. Small symbols retain
their original chunk kind and part-zero identity formula. These source-byte limits
do not guarantee a model token budget. Scanner/parser omissions are recorded and
exposed separately from source so excluded entries do not create fabricated chunks.

`ingestion/context.py` independently formats a structural prefix capped at 1,024
UTF-8 bytes. It includes bounded file/class/symbol labels, language, the logical
definition's signature, immediate parent class header, and up to four distinct
valid top-level imports in source order. AST extraction stays in the chunker;
imports and annotations are never resolved or executed. Every fragment of a symbol
receives the same context. Whitespace is normalized and clipped values end with
an ellipsis at a valid UTF-8 boundary. Displayed source, ranges, and content hashes
are unchanged. The combined embedding text is bounded to 5,122 bytes before the
encoder's task prompt; this is not a guarantee against token-based truncation.

`schemas/diagnostics.py` owns wire/storage models; `ingestion/diagnostics.py` owns
bounded collectors and fixed messages. The chunker optionally reports outermost syntax-error regions, missing
tokens (including anonymous punctuation), omitted definitions/top-level statements,
and oversized physical lines. Records have one-based inclusive ranges, fixed
messages, and bounded symbol hints; no source excerpts are copied. A collector
retains at most 100 records while preserving counts for every finding. The worker
shares one collector across a newly parsed job and logs only counts/cap status.
Recoverable warnings do not fail valid indexing. A separate scanner collector
counts excluded/unsupported/unreadable entries, retaining at most 100 records
with accepted file/UTF-8 byte totals and completion status. Skipped directories
count once, not once per unseen descendant; scanner sample order follows traversal.

The worker persists available scan/parser reports against each attempt before
embedding/publication, retaining useful diagnostics for failed jobs. Completed
snapshot reports commit with source/chunks in the publication transaction. An
unchanged accepted manifest reuses saved parser details/vectors; that job records
its new scan report without rewriting the original snapshot report. Startup
restores both report kinds from SQLite without consulting the worktree. Historical
missing reports remain explicitly unavailable. API snapshot diagnostics use the
same version guard as source; attempt diagnostics can describe unpublished candidates.
Frontend `diagnostics.tsx` displays counts, capped samples, and availability through
reusable collapsed panels. Requests/rendering are guarded by repository and search
version, and diagnostic strings are rendered as escaped text without source links.

The worker uses one indexing thread, writes candidate vectors before a SQLite
publication transaction, then swaps the in-memory snapshot under its state lock.
Failure leaves the previously published snapshot
searchable. One encoder instance handles document and query batches. The
snapshot records model ID, pinned revision, query and document prompts,
vector dimension, normalization, and chunking version. Retrieval validates
dimensions and finite values, L2-normalizes vectors, and ranks by cosine with
deterministic ties. `retrieval/grouping.py` then applies a shared selection policy:
one result per repository/version/symbol and exact source range, with top-K after
filtering. Scores/snippets remain those of winning fragments; other symbols backfill
the result list. Class/method ranges can overlap when they are distinct; exact
duplicate ranges collapse. All fragments remain in storage and candidate scoring.
Lexical and fused rankings use the same selector.
The Jina adapter is pinned to the documented model
revision, loads safetensors without remote code, and limits inputs to 2,048
tokens for this first CPU configuration. [Pinned model revision](https://huggingface.co/jinaai/jina-code-embeddings-0.5b/commit/4db235132dafbe56a8b9c5f59b59795ecf58a4a7)

The Jina adapter also records CPU device, float32 dtype, SDPA attention, and
last-token pooling in the embedding configuration used for versioning. A lazy
model factory supports independent offline tests; loaded models are reused for
documents and queries. Empty document batches do not load a model. Invalid
dimensions/nonfinite vectors are rejected, and out-of-memory batches reduce
toward size one before failing. The fixture validation command measures this
adapter directly and does not bypass or replace production scanning.

The scanner anchors file reads to the configured root using POSIX directory
descriptors or Windows directory-relative handles and skips links/reparse points,
hidden entries, common build and dependency
folders, known sensitive names, non-UTF-8 files, and likely binary content.
The first slice caps each file at 128 KiB and each repository at 500 files,
4 MiB of accepted source, and 2,000 chunks. Storage retains up to eight
repositories and 32 job records per data directory. Exclusions are name-based and
cannot detect secrets embedded in otherwise allowed source. Keep the server
on loopback and point it at folders you intend to index.

## Module interfaces

`retrieval/tokenization.py` defines the versioned code/query term policy.
`retrieval/lexical.py` builds an immutable inverted BM25 index over the same chunks
and `embedding_text` used by dense retrieval. It applies term-frequency saturation,
document-length normalization, positive log IDF, and shared grouping after scoring.
`retrieval/results.py` maps winning chunks to unchanged Section 6 results for both
modes; dense retains its cosine clamp while BM25 scores remain unbounded above.

Every `Snapshot` constructs its lexical index from `dense.chunks` before it can be
published or served. Startup reconstructs it from restored chunk text without
scanning or model calls. The lexical index therefore travels with the same
immutable snapshot reference as dense vectors and captured source. There is no
second active pointer, disk index, storage migration, or chunking-version change.
Retrieval policy `python-bm25-v1` is applied to existing snapshots on restore.
Lexical query dispatch bypasses query encoding and its configuration guard; dense
retains both. Indexing still creates dense vectors through the existing pipeline.
Frontend `search-controls.tsx` owns the mode/query controls; mode changes clear
results/previews, and the result summary shows mode and latency. The controls also
include Hybrid. See [lexical search](lexical-search.md) for exact semantics.

`retrieval/dense.py` and `lexical.py` expose bounded, ungrouped `candidates` using
the same deterministic ranking helper as their standalone searches. Their existing
`search` methods still group over the complete scored corpus. `retrieval/fusion.py`
owns pure chunk-level RRF and validates candidate scope/content before combining
one contribution per chunk per method, then applies shared final grouping.
`retrieval/hybrid.py` composes candidate rankers with validated immutable
`HybridConfig`; it verifies both use the same captured chunk tuple. No encoding,
storage, or source reads occur in fusion/composition. The API captures one snapshot
and encodes once, retaining that snapshot through concurrent activation. Dense and
hybrid require compatible embeddings; lexical bypasses that dependency. Candidate
windows and RRF k are configured at startup through Settings/environment and
applied as retrieval policy, without a storage/chunking migration. See
[hybrid retrieval](hybrid-search.md) for formula, limits, and failure semantics.

`create_app` composes the application from settings, an `Embedder`, a `SourceScanner`,
and an optional `GitImporter`. The scanner is a callable taking `(workspace, repository)` paths
and returning `ScanResult(files, report)`. Legacy/test adapters may return only a
mapping of relative paths to captured UTF-8 source; scanner details are then null.
Production defaults to `scan_python_report`; `scan_python` remains a files-only
compatibility wrapper. Scanner injection is an internal Python interface,
not an HTTP option. Test scanners operate only on controlled fixtures and do not
certify production file-read protections.

`ingestion/github_url.py` owns the public GitHub URL allowlist/canonical identity.
`ingestion/remote_http.py` owns anonymous verified HTTPS, public-DNS address pinning,
safe status mapping, and byte/deadline enforcement. `ingestion/git_manager.py`
implements `GitImporter.prepare(workspace, source)` as a context manager yielding
`GitCheckout(path, commit_sha, omissions)`. It resolves a GitHub default-branch
commit, acquires a bounded commit archive, validates archive paths, writes regular
files into a private workspace temporary folder, and checks Python bytes against
that commit's Git tree blob IDs. No Git commands, hooks, submodules, imports, or
builds run. Its context owns cleanup; archive symlink/special omissions merge into
the scanner report. The same scanner then captures local and remote source.

The worker adds `CLONING` progress for public imports and uses actual Git commits
instead of local manifest-only revisions. Remote version identity includes both
commit and captured manifest/configuration. Failed acquisition/reindex preserves
the completed snapshot. Network, archive, scanner, parser, and storage contracts
remain independently testable. Frontend `imports.tsx` owns the source selector/form;
`source-links.ts` derives safe GitHub links from result commits while internal
previews remain version-pinned. See [public imports](public-git-imports.md).

The scanner owns safe source capture; the chunker owns parsing and source ranges;
the embedding adapter owns vector generation; retrieval owns validation and ranking;
the worker owns jobs and snapshot publication; the API owns HTTP validation and
error mapping. Frontend API access, diagnostic rendering, and source/result rendering
remain separate modules. Keep these responsibilities distinct as later increments add import options
and retrieval modes.

`ingestion/source_policy.py` defines shared capture limits, decoding, exclusions,
and result/error interfaces. `file_scanner.py` preserves public imports and the POSIX
descriptor scanner, dispatching native Windows capture to `windows_scanner.py`.
`windows_handles.py` isolates lazy ctypes bindings: inspect the workspace handle's
final path, enumerate directories through handles, open one child name relative to
its parent without reparse processing, check opened attributes, and read bounded
bytes. Junctions/reparse entries and Windows hidden attributes are reported rather
than followed. No path-based fallback is used on Windows. Native NTFS capture,
replacement-race cases, and API lifecycle pass on this host; Linux/macOS execution
remains pending. See [native development](cross-platform-development.md).

`dev.py` provides platform-native setup/doctor/backend/frontend/check commands.
It selects separate Python environment/data directories per OS, validates Node,
and delegates to existing tools. Backend reload and Vite hot updates support app
editing; imported-code edits still require explicit reindexing. It does not share
runtime databases or native packages across operating systems.

## Persistence boundaries

`storage/models.py` defines the shared immutable snapshot. `storage/sqlite.py`
owns metadata transactions and recovery records. `storage/vectors.py` implements
the replaceable `VectorStore` interface using Qdrant local mode. Each repository
version gets a separate Qdrant directory so an interrupted candidate catalog write
cannot damage the active catalog. Qdrant clients close their collection handles
before publication or cleanup; a root file lock enforces one application owner.

`storage/store.py` coordinates staging, restoration, and cleanup. SQLite is the
publication authority; no distributed transaction is claimed. Unreferenced vector
versions are safe garbage and removed later. Search remains exact cosine ranking
in the bounded in-memory index, restored from Qdrant at startup. Vectors are stored
with DOT distance to preserve normalized float32 values without storage-side
renormalization. Restore validates dimensions, finite/unit vectors, chunk IDs, and
repository/version payload filters before activating anything in memory.

See [storage operations](storage.md) and the [Phase 3 report](phases/phase-03-storage.md).

## Benchmark boundaries

`app/benchmark/` composes pinned corpus preparation, production worker/storage
indexing, retrieval, judgment review, and deterministic saved-prediction evaluation.
`GithubImporter.prepare(..., commit_sha=...)` accepts exact internal benchmark pins;
the public import API still uses default branches. A benchmark-only capture adapter
reads private validated archive output on Windows with the same Python exclusions
and budgets. It never accepts arbitrary worktrees and does not certify the production
POSIX scanner. Captures are replayed from completed snapshots for pretrained indexing.

The runner uses one saved Jina corpus for BM25/dense/hybrid and validates every hit
against its captured source range. Artifacts retain corpus/model/policy fingerprints,
runtime/hardware, predictions and warm timings. Metrics use symbol judgments with
macro Recall@5, MRR@10, and graded nDCG@10. Draft judgments are rejected by default;
explicit draft runs are prominently provisional. Human review of the 60-query set
was deferred by the user, so no final benchmark-quality claim is made. No HTTP
contracts or frontend types changed. See [benchmark procedure](../experiments/README.md).

## Explanation boundaries

`app/rag/provider.py` defines `AnswerProvider`, explicit `LLMConfig`, and the optional
fixed-loopback Ollama transport. It accepts system instructions, evidence JSON,
and a response JSON schema, returning answer JSON or `ProviderUnavailable`. It owns
timeouts and transport/output budgets, not retrieval or citation authority. Default
configuration disables generation; tests inject a provider without network/model calls.

`app/rag/context.py` is a pure whole-snippet context assembler with a UTF-8 byte
budget and source-as-untrusted-data instructions. `app/rag/service.py` validates
retrieved hits against a captured `Snapshot`, controls inference concurrency,
validates structured claims/source quotes/ranges, and constructs trusted citation
metadata. It cannot prove semantic entailment. `schemas/explanation.py` defines the
new HTTP and internal model-output schemas without changing existing chunk fields.

HTTP composition captures one completed snapshot, uses the same retrieval dispatch
for search and ask, and passes that snapshot to the answer service. The service
never reads worktree paths or performs a second active-snapshot lookup. Status and
generation routes are independent of ordinary search. `frontend/src/explanations.tsx`
owns capability/answer/source state, invalidates pending results when inputs change,
and opens citations with the answer's version through the existing source API.
`api.ts` shares the new request/response types; `results.tsx` supplies line rendering.
See [explanations](explanations.md) for configuration, service privacy, and limits.

## Integration and request ownership

`app/request_limits.py` is an ASGI intake boundary: it counts actual `/api/` POST
bytes before JSON parsing, caps them at 64 KiB, and replays the bounded body to the
existing routes. It performs no ingestion or model work. `storage/validation.py`
checks source paths, chunk identity/uniqueness, inclusive ranges, exact text, and
hashes without I/O. `SnapshotStore` invokes it before staging and while restoring;
the storage format and schema version remain unchanged.

`frontend/src/search-session.ts` owns asynchronous search/source state through
`SearchTransport`. Generation counters invalidate older success/error callbacks
when inputs change, a new request starts, previews close, or the view unmounts.
React subscribes with `useSyncExternalStore`; result mode/query come from the submitted
request. It makes no import decisions and does not cancel server-side inference.
`indexing.ts` owns job polling with an AbortSignal and injectable wait; cancellation
stops view updates without claiming to cancel backend jobs. The composition view
retains accepted job IDs for resume, handles repository refresh, and exposes
completed snapshots while another job runs. `source-preview.tsx` owns keyboard
focus, source loading, Escape/close, and shared preview layout; callers restore
focus to the opening control. `CodeLines` remains the common bounded scrolling view.

`tests/test_integration.py` exercises the full API/storage lifecycle with portable
captured source and a separate native-production scanner variant on each OS. It also tests
restart corruption and request/resource limits. Frontend session/polling tests run
without a browser. The CI matrix discovers these tests on Ubuntu, Windows, and macOS,
with explicit offline/disabled providers. Actual remote CI execution and browser
acceptance remain recorded gates, not claims inferred from workflow configuration.

Phase 4–10 and the 10A native Windows increment are implemented; live LLM verification/answer review, benchmark
human review, Linux/macOS execution, and manual browser acceptance remain separately
tracked. The next increment is final delivery/acceptance. Verify pretrained inference
and measure CPU memory, indexing time, and latency before selecting the default
semantic encoder.

## Search intelligence on Windows

The [demo](ml-demo.md) exercises four read paths on a single completed snapshot.
`SearchService` ranks independent queries. The comparison service shares scored lists,
retains per-column source fragments and separates stage timings. A lazy local Qwen
scorer may rescore a grouped hybrid pool. `Runtime` serializes neural work and owns
the active device independently of the versioned embedding recipe.

`exploration` reduces each symbol to one normalized vector. A bounded map worker
projects them on demand. Neighbor search compares the original vectors. All
cross-view selections carry their repository ID and version to source previews.

`learning` stores votes and numeric parameters in a separate SQLite database. A
bounded in-memory session holds the candidate features and vectors needed for
immediate feedback. Training uses query-disjoint groups and immutable inputs.
A single worker produces inactive candidates. Compare-and-set activation and rollback
persist independently of snapshot cleanup. Profiles are scoped by repository,
feature schema, chunking, encoder, hybrid settings and reranker revision.
The sample replay route exists only in the marked demo workspace.
