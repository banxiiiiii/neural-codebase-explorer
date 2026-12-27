# API contract

The backend Pydantic models in `backend/app/schemas/` are the source of truth.
Run the API and open `/docs` for the generated OpenAPI contract.

The Phase 8 [benchmark CLI](../experiments/README.md) is separate from HTTP. Its
pinned corpus and review/prediction artifact schemas do not add API fields or change
Section 6/frontend wire types. The internal Git importer can prepare exact benchmark
commits; public `POST /api/repos` behavior remains default-branch import.

| Method | Path | Current behavior |
| --- | --- | --- |
| GET | `/api/health` | Process status and configured embedding backend ID |
| GET | `/api/evaluation` | Saved retrieval and intent aggregates plus current process readings |
| POST | `/api/imports/pick` | Local native dialog for a folder or Python file. Returns a relative path or null on cancel |
| POST | `/api/repos` | Accepts local folders, single Python files or public GitHub HTTPS URLs, returns `202` with `repo_id` and `job_id` |
| GET | `/api/repos` | Repository metadata, with a nullable active index version and source revision |
| GET | `/api/jobs/{job_id}` | Job status, progress from 0 to 1, and a nullable error |
| GET | `/api/jobs/{job_id}/diagnostics` | Available scan/parser details for a retained indexing attempt, including failed jobs |
| POST | `/api/search` | Ranked results from one repository's active index |
| POST | `/api/graph` | Static relationships within two steps of an indexed symbol |
| POST | `/api/graph/learned` | Snapshot-trained GraphSAGE neighbor preview |
| POST | `/api/impact` | Reverse dependency paths and experimental review priorities |
| POST | `/api/expand` | Original and expanded BM25 rankings |
| POST | `/api/adapter` | Temporary query adapter training and Dense comparison |
| POST | `/api/clones` | Potential duplicate implementations for one callable |
| POST | `/api/anomalies` | Repository-wide function and method outliers |
| GET | `/api/explanations` | Explanation configuration status; does not contact a model |
| POST | `/api/ask` | Optional explanation with citations validated against one retrieved snapshot |
| GET | `/api/repos/{repo_id}/files` | Sorted list of captured repository-relative Python paths |
| GET | `/api/repos/{repo_id}/source?path=...&index_version=...` | Captured source text, relative path, version, and source revision |
| GET | `/api/repos/{repo_id}/diagnostics?index_version=...` | Saved diagnostics for the same completed snapshot used by search/source |

Search example:

```json
{
  "repo_id": "<ID from import>",
  "query": "Where do we normalize inputs before forecasting?",
  "mode": "dense",
  "top_k": 10,
  "rerank": false
}
```

The response includes `repo_id`, `index_version`, the trimmed query, ranked
`results`, and `latency_ms`. Results carry the fields specified in Section 6.
Line numbers are one-based and inclusive. Dense scores are cosine similarities;
lexical scores are positive BM25 values, which can exceed 1; hybrid uses RRF scores.
Scores are relative
to the selected method/query/corpus and are not calibrated across modes. Dense
is the default. Unsupported remote sources receive HTTP 400. See optional reranking below.

## Query intent (Phase 19)

`POST /api/search` accepts the same request. A successful response can include
an optional top-level `intent` alongside `results`, including on an empty result
list. For example, a query of `normalize_inputs` returns an object like
`{"label":"exact_symbol","score":0.9848}` (rounded here).

| Label | Intended request |
| --- | --- |
| `exact_symbol` | Look up a named identifier, qualified symbol or file |
| `semantic` | Find or explain behavior described in words |
| `test_discovery` | Locate tests and coverage |
| `class_discovery` | Find classes or subclasses |
| `similarity` | Find related or equivalent implementations |

Each of these labels includes a finite `score` in [0, 1] from the local
classifier. This uncalibrated score concerns only query intent. The classifier
returns `{"label":"uncertain"}` without a score for insufficient evidence or
ambiguous scores. If the packaged model is unavailable the response omits
`intent`. Server latency includes classification.

The field is advisory in manual modes, including reranking and feedback.
Auto can use the prediction when choosing a retrieval method.
The classifier receives only the trimmed query
and stores no query history. See [evaluation and limits](phases/phase-19-query-intent.md).

## Automatic routing (Phase 20)

`POST /api/search` accepts `"mode":"auto"`. Only Auto includes the response
field `route`, an object containing the actual `mode` (`lexical`, `dense` or
`hybrid`) and a human-readable `reason`. The score scale follows that mode.
Auto falls back to lexical on incompatible indexes or failed query encoding.
Reranking, feedback and adaptive ranking require explicit hybrid mode and
return 400 with Auto. Compare keeps fixed baselines. Ask accepts fixed modes
only. For Auto the UI passes the resolved mode after a successful search.

## Snapshot analysis (Phases 21–23)

All three POST bodies require `repo_id` and `index_version`. Optional `top_k`
is an integer from 1 to 50, default 8. Graph and clones also require
`symbol_id`. An unknown repository or symbol returns 404. Missing active or
stale versions return 409. Invalid payloads return 422. Results echo
`repo_id` and `index_version`. Each entry in `results` contains a relative
`score` in [0, 1] and a `source` object with `symbol_id`, `symbol_name`,
`chunk_id`, `file_path`, `start_line` and `end_line` for the first indexed
fragment. Lines are one-based and inclusive. Use the returned version for
source requests. Scores are specific to each method.

- `/api/graph` returns direct neighbors first with `relations` described from
  the seed and `via: null`. Two-step neighbors carry an empty relation list
  and a representative intermediate source reference in `via`. Links are
  inferred from syntax and can be missing or ambiguous.
- `/api/clones` reports `eligible` for the seed. Ineligible symbols return
  an empty list. Eligible pairs scoring at least 0.65 include `syntax` and
  `operations` overlap in [0, 1] and `cosine` in [-1, 1]. Scores are
  uncalibrated. The seed is excluded.
- `/api/anomalies` returns `count` of complete callables and `minimum` (8).
  Too few or identical observations yield an empty list. Rows scoring at
  least 0.55 include up to two `differences` with `metric`, `value` and
  `median`. The comparisons are descriptive and do not imply defects.

## Evaluation and search insights (Phases 24–27)

**GET /api/evaluation** takes no parameters. The response includes draft
`status`, benchmark run fingerprint `run`, `encoder`, `retrieval`, `intent`
and `runtime`. The retrieval object has `all`, `dev` and `test` splits, each
with lexical, dense and hybrid rows. Each contains `queries`, `recall_at_5`,
`mrr_at_10`, `ndcg_at_10`, `latency_p50_ms` and `latency_p95_ms`.
The packaged aggregates score the saved predictions against the current draft
dataset. The run fingerprint identifies the original prediction run.
Intent includes ordered `labels`, confusion `matrix` (expected rows, predicted
columns), per-class `metrics` (precision, recall, f1), `count`, `accuracy`,
`coverage` and `macro_f1`. The final column counts uncertain predictions.
Runtime contains cumulative `cpu_seconds`, nullable `rss_mib` and nullable
`cuda` with allocated and peak MiB. A missing or invalid saved report gives
503. The UI separately requests the active scope's existing ranker history.

**POST /api/search** has no new required inputs. These additive response
fields leave the Section 6 results and line ranges unchanged.

- `confidence` is available on nonempty Hybrid searches with feedback or
  adaptive ranking. It reports `state` (collecting, ready, inconclusive or
  unavailable), matching `groups`, `train`, `validation`, demo flag
  `simulated` and `estimates` by symbol ID. Only ready estimates contain
  values in [0, 1]. Optional `brier` and `baseline` compare held-out mean
  squared error with a constant training vote rate. The pilot estimates the
  chance of a useful vote among judged results at an original rank.
- `suggestion` contains an unvoted `symbol_id` from this session and a
  `reason` of `uncertainty`, `disagreement` or `margin`. It is absent when
  no result is suggested. **POST /api/feedback** returns updated `order`,
  `votes` and the next `suggestion` or null. Dismissal is local to the UI.
- `rationales` maps returned chunk IDs to initial ranking `method`, `total`,
  optional prior-stage `original_rank` and `contributions` (name and signed
  value). BM25 groups terms beyond the first seven when over eight terms
  contribute. Hybrid uses chunk positions inside each RRF candidate window.
  An activated ranker reports the linear score that ordered the hits. Its
  total can differ from the underlying retrieval score. Dense and successful
  neural scoring expose no internal contributions. Local votes can subsequently
  reorder results without changing these initial explanations.

## Stage B experiments (Phases 28–31)

All four POST requests require `repo_id` and `index_version`. The server
selects one completed snapshot and echoes both fields. A stale or missing
active version gives 409, an unknown repository or symbol gives 404 and
invalid bodies give 422. Optional integer `top_k` accepts 1–50. The two
symbol methods default to 8 and require `symbol_id`. The two query methods
default to 10 and require a trimmed `query` of 1–1000 characters.

- **GraphSAGE** at `/api/graph/learned` returns `metrics` with static
  undirected `edges`, matched positive/negative `pairs`, held-out
  `validation` count and nullable `baseline` and `learned` agreement.
  The latter are fractions with half credit for ties. Each entry in
  `results` has a versioned `source` reference, learned `cosine`, original
  `baseline` cosine and direct `relations`. An empty list can mean the
  selected symbol is isolated or there are fewer than five training and
  validation pairs combined. No independent link is asserted for neighbors.
- **Change impact** at `/api/impact` takes `change` of `signature`
  (default) or `behavior`. The response includes `count` before truncation
  and `results` ranked by experimental `score`. Each `path` contains one
  to three ordered steps with `relation` and `source`. The last step is
  the potential dependent. The score has no calibrated failure interpretation.
- **Query expansion** at `/api/expand` accepts integer `max_terms` from 1–5
  (default 3). It returns `terms`, the number of positive `dense_seeds`,
  BM25 `baseline` and expanded `results`. If the query encoder is unavailable
  or incompatible the lexical seeds still work. Empty terms preserve BM25.
- **Embedding adapter** at `/api/adapter` returns original Dense `baseline`,
  preview `results`, `rank`, `training` and `validation` question counts,
  demo flag `simulated` and validation pair agreement `before` and `after`.
  These last two are null with `state: collecting`, which returns empty
  preview results. Otherwise state is `improved` or `inconclusive`. A
  concurrent trial or incompatible encoder gives 409. An unencodable
  zero vector gives 422. Unavailable feedback or encoding gives 503.

Query comparisons return standard SearchResult rows in both lists.
All previews use one-based inclusive ranges and the returned snapshot version.
The experiments never save new votes, activate a model or change the index.
An explicit vote that completes a positive/negative pair now reserves the
question's stable split ordinal immediately, shared with Phases 16 and 25.

## Optional explanations (Phase 9)

Live provider API/model verification is scheduled for Phase 11 by user decision;
automated HTTP and injected-provider coverage continues throughout development.

Existing Section 6 chunk/search/source contracts remain unchanged. New Pydantic
schemas are in `app/schemas/explanation.py`; matching types are in `frontend/src/api.ts`.

`GET /api/explanations` returns `enabled`, `provider` (`disabled` or `ollama`),
nullable `model`, `source_destination` (`none` or `ollama_loopback`), and `message`.
`enabled` reflects explicit configuration, not a live service/model health check.

```json
{
  "repo_id": "<ID from import>",
  "question": "Where are inputs normalized?",
  "mode": "hybrid",
  "top_k": 5,
  "index_version": "<completed snapshot version>"
}
```

Only `repo_id` and `question` are required. Trimmed nonblank lengths are 1–128
and 1–1000 characters respectively. `mode` is `dense`, `lexical`, or `hybrid`
(default hybrid); `top_k` is a strict integer 1–8 (default 5). `index_version`
is optional/null, at most 128 characters; when supplied it must match the active
snapshot. Extra request fields are rejected. Clients supply no source snippets,
prompts, provider addresses, or credentials. The server retrieves evidence itself.

The response contains `repo_id`, `index_version`, `status` (`answered` or
`insufficient_evidence`), plain-text `answer`, and `citations`. Each citation has
`chunk_id`, `file_path`, `symbol_name`, `commit_sha`, `start_line`, and `end_line`.
Ranges are one-based, inclusive subranges of supplied snippets. Server-assigned
`[1]` references match citation-array positions. Paths/revisions come from the
snapshot, never model-supplied metadata. The server requires an exact nonblank
source quote per citation, but quotes are internal validation input, not response
fields. This verifies source locations/text, not semantic correctness of claims.

No retrieved evidence or a valid model abstention returns HTTP 200 with
`status: "insufficient_evidence"` and no citations. All claims require validated
citations; invalid output is rejected in full. Open citations through the existing
source endpoint with the **answer's** `index_version`; a later reindex may return
409 instead of showing a different version.

| HTTP status | Meaning |
| --- | --- |
| 404 | Unknown repository when explanations are enabled |
| 409 | Missing completed snapshot, stale requested version, or incompatible dense/hybrid encoder |
| 422 | Invalid request |
| 502 | Model answer/schema/citations could not be validated |
| 503 | Explanations disabled, provider/transport failure, concurrent generation, or query-embedding failure |

Disabled configuration is checked before repository lookup/retrieval. No provider
calls occur in that state. Error bodies use the existing `{"detail": "..."}`
shape without raw provider output or prompts. See [setup and limits](explanations.md).

## BM25 lexical search (Phase 6)

Set `mode: "lexical"` in the existing search request. No Section 6 response fields
change. Frontend types and controls support Dense / BM25 lexical / Hybrid with
selected mode and server-reported latency. Switching modes clears old results/previews.

BM25 scores the exact same stored chunks and `embedding_text` used for document
embedding. Unicode-normalized, case-folded terms include whole identifiers and
unique snake/camel/acronym/digit parts per occurrence; punctuation/path separators
split words. Thus `normalize_inputs` and `normalize inputs` share terms. File paths
and symbol names appear through the existing bounded embedding-context prefix.
There is no stemming, stopword list, phrase parser, substring search, or exact-only
identifier filter. Matches are OR-style across unique query terms: an unknown
whole identifier can still match a known part.

The fixed scoring policy is `python-bm25-v1`, `k1=1.5`, `b=0.75`, with positive
log IDF. Corpus statistics include all chunks/fragments in that snapshot before
result grouping. Only positive matching scores are eligible. Queries without
matching terms return an empty list rather than zero-score filler results. Existing blank
query validation remains 422, top-K remains 1–50, and unknown/no-completed repositories
return 404/409. Shared grouping/ties and exact source ranges remain unchanged.

Lexical queries never call the embedding backend or take its query lock. A changed
encoder still returns 409 for dense/hybrid requests but allows lexical queries over saved
chunks. All modes use a single completed snapshot per request. Reindex/failure/
restart behavior and version-pinned source/diagnostic guards remain the same for
local and public imports. Startup deterministically rebuilds BM25 from captured
chunk text without reading the worktree or re-embedding. No database migration,
chunking-version change, or reimport is needed for this retrieval policy.
See [lexical implementation and formula](lexical-search.md).

## Hybrid search (Phase 7)

Set `mode: "hybrid"` in the existing request. The backend captures one active
snapshot and encodes the query once, retrieves bounded **ungrouped** dense/BM25
chunk rankings from that snapshot, and applies equal-weight reciprocal rank fusion:

```text
RRF(chunk) = sum of 1 / (k + one_based_rank) over rankings containing that chunk
```

Default policy `chunk-rrf-v1` uses 50 candidates per method and `k=60`. Server
environment variables `NCE_DENSE_CANDIDATES` and `NCE_LEXICAL_CANDIDATES` accept
integers 1–2000; `NCE_RRF_K` accepts 0–1000. Invalid configuration fails startup.
These are server policy settings, not new search request fields. Changing them
does not require reindexing or change source versions. Final `top_k` remains 1–50.

Component rankings use deterministic score/path/start/ID ties. RRF ignores raw
cosine/BM25 score scales. A chunk receives one contribution per method; duplicate
IDs within a ranking are counted once with compact unique ranks. Votes combine
only for the exact same chunk. Conflicting chunk data or mixed repository/version/
commit candidates are rejected. The shared symbol/exact-range grouping policy
runs **after fusion**, with final RRF/path/start/ID ties and top-K after grouping.
Different fragments of a symbol do not pool votes or concatenate source.

RRF returns the winning chunk's original ID, symbol, commit, code, and inclusive
range. Scores are relative rank values, not probabilities, cosine similarities,
or BM25 scores. With two rankers and default k, the maximum is `2/61`.
An absent chunk contributes zero from that method. Empty component rankings
contribute nothing; if both are empty the result list is empty. Dense candidates
include nonzero document vectors even when cosine is zero/negative, matching dense
ranking semantics; BM25 candidates require positive matches.

Candidate windows apply before final grouping and can yield fewer results than
`top_k`; the backend does not expand windows to fill slots. Pure dense/lexical
modes keep their existing exhaustive scoring/grouping behavior. Hybrid requires
compatible saved embeddings just like dense (409 on mismatch); query encoding
failure returns 503 without silently changing to lexical. Empty snapshots return
no results without query encoding. Lexical remains independently usable.

All Section 6 wire fields, source guards, and persistence contracts are unchanged.
Restart restores vectors and rebuilds lexical data from saved chunks, so hybrid
needs no new disk index or live source/network read. An in-flight request retains
its captured snapshot even if another version publishes during query encoding.
See [hybrid policy and examples](hybrid-search.md).

## Local selection and single-file imports (Phase 18)

The normal local app posts `{"source_type":"local"}` for a folder or
`{"source_type":"local_file"}` for a Python file to `/api/imports/pick`.
The picker accepts no initial path from the caller. It starts at the configured
workspace on the backend desktop. It requires a loopback client and host, matching
`Origin` and `X-NCE-Picker: 1`. It is absent from demo mode. Responses include
`{"source":"src/forecast.py"}`, `{"source":"."}` for the workspace itself, or
`{"source":null}` on cancel. Selection never starts a job. Invalid paths return
400, nonlocal or missing browser guards 403, another open dialog 409, invalid
request fields 422, and unavailable dialogs or a five-minute timeout 503.

To index only the selected file, post
`{"source_type":"local_file","source":"src/forecast.py"}` to `/api/repos`.
The same workspace and exclusion rules apply to manual paths and dialog selections.
The worker rechecks the file before capture. Unreadable, binary, oversized or
non-UTF-8 input fails the job. The repository records the workspace-relative path
and `local_file` type. Its single captured source path is the basename, e.g.
`forecast.py`, in files, results and previews. Folder imports keep their existing
identity and default `local` type. Source ranges remain one-based and inclusive.

## Public GitHub imports (Phase 5)

Use `{"source_type":"public_git","source":"https://github.com/owner/repo"}`.
`source_type: "local"` remains the default.
Only GitHub public default branches are supported. HTTPS is required, with no
credentials, explicit port, query, fragment, or nested web path. A trailing `.git`
and slash are allowed; casing is normalized for identity. Invalid/unsupported URLs
return 400 before enqueue. Duplicate pending canonical URLs return the same job.

Remote jobs include `CLONING` for bounded source-archive acquisition before the
existing scan/parse/embed/index stages. This uses anonymous GitHub API/codeload
requests rather than invoking Git. Missing/private/empty repositories, rate limits,
timeouts, moved repositories, invalid/oversized archives, and inconsistent Python
blob contents produce failed jobs with safe actionable errors. Existing enqueue
503 behavior remains. No credentials, hooks, scripts, submodules, or custom refs
are executed or fetched. Moved URLs require the current canonical URL.

`Repository.source` is the canonical GitHub URL. Its `commit_sha` and all remote
search/source revisions are the resolved 40-character Git SHA. Remote versions
include commit plus captured manifest/configuration. Reimport fetches the current
default branch; unchanged versions reuse vectors, while a new commit produces a
new index version. Restart needs no remote access. Failed reimports retain the
previous completed snapshot and diagnostics. Capture and publication use the same
boundaries as local imports.

Commit-pinned frontend links are derived from the result commit, repository URL,
encoded source path, and inclusive `#Lstart-Lend` range, without adding response
fields. Internal source/diagnostic previews retain version guards. Archive links
and special files are omitted and merged into existing scanner report codes;
failures before scanning may have null reports. See [public import operations](public-git-imports.md)
for network pinning, byte/time budgets, archive validation, and supported-platform limits.

Task 4.1 adds class definitions alongside function/method chunks. Classes may
therefore appear as search results with their qualified symbol names and full
contiguous definition ranges. The existing Section 6 schemas already support
`chunk_type: "class"`; no response fields or TypeScript wire types change.
Reimport to upgrade older snapshots to the new chunking version. See the result
grouping rules below for class/method overlap.

Task 4.2 adds bounded module-level statement blocks, identified by synthetic
`<module>:N` symbol names within each file. Existing `chunk_type: "module"` support
is used internally; search/source wire fields remain unchanged. Module snippets
are contiguous original source ranges. Limits are 80 lines / 4,096 UTF-8 source
bytes, not a model-token guarantee. Task 4.3 splits oversized statements and
definitions into contiguous source fragments. A physical line larger than the
byte limit is still omitted, as are syntax-error regions. Reimport older snapshots
to index the new chunks.

Fragments of one logical symbol share `symbol_id` and `symbol_name`, with distinct
`chunk_id` values and exact individual inclusive ranges. The existing internal
`chunk_type: "subchunk"` is used; search/source response fields are unchanged.
Search selects the highest-scoring fragment of each symbol. Fragments can start
inside a definition and are not promised to be standalone valid Python.
Captured source previews still contain the full file, including omitted lines.

Task 4.4 enriches internal `embedding_text` with bounded signatures, parent headers,
and module imports. The prefix is at most 1,024 UTF-8 bytes and does not appear in
displayed snippets or source previews. Public file paths/names and original source
are not clipped. Wire fields and frontend types remain unchanged. Reimporting
upgrades old representations through the new chunking/index version; existing
published snapshots remain readable until replaced.

Task 4.5 adds parser diagnostics and source-free warning summaries in
backend logs. Recoverable parse warnings do not change the job response schema:
indexing can complete with valid chunks and a null `error`. Per-job diagnostic
persistence and HTTP/frontend reporting are available through the endpoints below.

For local worktree imports, `commit_sha` carries a
`snapshot:<sha256>` revision for the captured Python files. The prefix
distinguishes this value from a Git commit SHA. Pass the search response's
`index_version` when opening a hit. If a newer snapshot has been activated,
the source endpoint returns HTTP 409 and the UI prompts the user to search
again. A repository with no completed index also returns HTTP 409 for search
and source reads.

Application errors use `{"detail":"message"}`. Request validation errors use
FastAPI's HTTP 422 response with a list of field errors in `detail`.

## Result grouping (Task 4.7)

Retrieval sorts eligible candidates by descending method score, then file path,
start line, and chunk ID. It selects at most one hit per repository/version/symbol
and at most one hit per exact repository/version/file/start/end range, applying
`top_k` after filtering. Other symbols fill the remaining slots when available.
The response can contain fewer than `top_k` results when fewer distinct symbols
and ranges exist. All fragments remain stored and eligible for later queries.

The winning fragment's score, snippet, chunk ID, and inclusive range are returned
unchanged. There is no score aggregation or concatenation of noncontiguous source.
Classes and their methods are separate symbols: partially overlapping or nested
ranges remain eligible. Exact duplicate ranges collapse to the first ranked hit;
another fragment of the skipped symbol remains eligible if it has a distinct range.
Grouping changes retrieval selection, not the stored Section 6 chunk schema.

## Indexing diagnostics (Task 4.6)

Both endpoints return this shape; no existing repository/job/search/source fields
were changed. Python schemas live in `schemas/diagnostics.py`; frontend wire types
live in `src/api.ts`.

```json
{
  "scope": "snapshot",
  "repo_id": "repository-id",
  "index_version": "completed-version",
  "job_id": null,
  "job_status": null,
  "report": {
    "scanner": {
      "records": [
        {"code": "generated_file", "file_path": "schema_pb2.py", "message": "Entry skipped: generated file."}
      ],
      "counts": {"generated_file": 1},
      "truncated": false,
      "accepted_files": 2,
      "accepted_bytes": 124,
      "complete": true
    },
    "parser": {
      "records": [
        {"code": "definition_omitted", "file_path": "partial.py", "start_line": 4, "end_line": 6,
         "message": "An invalid or unnamed definition was omitted.", "symbol_name": "Broken"}
      ],
      "counts": {"definition_omitted": 1},
      "truncated": false
    }
  }
}
```

For `scope: "snapshot"`, `index_version` is the active completed version and both
job fields are null. Pass the search response's version, just as for source reads.
Unknown repositories return 404; no completed index or a stale version returns
409. Omitting the version selects the current completed snapshot. Reports never
read or reparse the live worktree. Historical snapshots without saved diagnostics
return `report: null`; reindex to collect details under `python-definitions-v7-reports`.

For `scope: "job"`, `job_id` and `job_status` identify the retained attempt.
`index_version` is nullable until a candidate manifest/configuration is derived;
a failed attempt's candidate version is **not** a promise of an active index.
Unknown or evicted jobs return 404. Reports can be null before collection, for
early failures, or for historical jobs. `scanner` and `parser` are independently
nullable when their details are unavailable. Legacy injected scanners returning
only a file mapping provide no scanner report. Empty counts/records mean collection
ran without findings; null means unavailable.

Each stage retains at most 100 finding records. `counts` includes all events per
code, including those beyond that cap; absent keys mean zero. `truncated` means
records were dropped from that report, separately from source omissions. Scanner
records contain code/path/fixed message; parser records also contain actual
one-based inclusive line ranges and an optional symbol hint capped at 160 characters.
They contain no source excerpts, exception details, or embedding text. React
renders paths/hints as text. Scanner paths can refer to skipped entries that have
no captured source; the UI does not offer source links for diagnostic records.

Scanner codes:

| Code | Meaning |
| --- | --- |
| `hidden_entry` | Dot-prefixed file/directory or Windows hidden attribute |
| `excluded_path` | Named dependency, build, or sensitive directory/entry |
| `symlink` | Symbolic link, junction, or Windows reparse entry; not followed |
| `unsupported_language` | Regular file without the supported `.py` suffix |
| `sensitive_file` | Known sensitive Python filename |
| `generated_file` | Known generated Python suffix |
| `oversized_file` | File exceeds 128 KiB |
| `binary_file` | Null byte found |
| `non_utf8` | Source cannot be decoded as UTF-8 |
| `invalid_path` | Filename cannot be encoded as UTF-8; a placeholder is recorded |
| `special_file` | Nonregular entry such as a FIFO |
| `read_error` | Entry or repository could not be read |
| `scan_limit` | Traversal exceeds the entry/depth budget; import fails |
| `source_limit` | Accepted file/byte budget exceeded; import fails |
| `unsupported_platform` | No capture adapter for this OS; import fails |

Excluded directories count once; their descendants are not traversed or counted.
Scanner samples follow filesystem traversal order and may vary between attempts.
`accepted_files` and `accepted_bytes` count captured UTF-8 source, including partial
capture before a limit. `complete: false` marks an aborted scan report;
`true` means traversal finished, potentially with skipped entries. Read failures
on individual entries/subdirectories are recorded and skipped; unreadable roots
fail the job. This is an omission report, not a guarantee of exhaustive discovery.

Parser codes are `syntax_error`, `missing_syntax`, `definition_omitted`,
`module_statement_omitted`, and `line_omitted`. Counts describe recovery/omission
events and may overlap; they are not a CPython validation or lint result.
Reports saved before a failed parse/chunk-limit attempt describe only work reached.

An unchanged accepted-source/configuration manifest reuses saved chunks/vectors
and parser diagnostics. The new job records its current scan findings, while the
completed snapshot retains its original report. For example, adding an excluded
generated file changes the attempt report without changing the active version.
Failed attempts preserve available reports without replacing completed snapshot
details. Job reports survive independently until their jobs are evicted.

## Intake and source integrity hardening (Phase 10)

All `/api/` POST bodies are limited to **65,536 bytes inclusive** before JSON
parsing or provider/ingestion work. Larger declared or actual bodies return HTTP
413 with `{"detail":"Request body exceeds the 64 KiB limit."}`. Actual bytes
are counted even without Content-Length or with a falsely low value. Invalid or
duplicate Content-Length values return 400. Existing field limits still apply
and fit inside this intake budget. No successful-response fields or frontend
wire types change; the client displays these errors through its existing handler.

Snapshot staging and restart now verify unique chunk IDs, captured relative paths,
repository/version/commit identity, source range bounds, exact original snippet text,
and content hashes. A corrupted completed snapshot fails startup instead of serving
conflicting search/source text. No paths are reopened during validation. Stored
schemas and chunking versions are unchanged; this is integrity validation, not a
tamper-proof audit or automatic repair. See [operations](integration.md).

## Persistence and recovery (Phase 3)

Wire fields and TypeScript interfaces retain the Section 6 schema. Repository
metadata, up to 32 retained jobs, active index versions, captured files/chunks,
and vectors survive restarts in the configured data directory. Source endpoints
continue to serve captured text even if worktree files have changed or disappeared.

An interrupted nonterminal job becomes `FAILED`, with null progress and an error
asking the user to import again. Jobs are not resumed automatically. Reimporting
unchanged captured source with the same chunking/embedding configuration reuses
the completed version while recording a new job.

Dense/hybrid search returns HTTP 409 with `Embedding configuration changed. Reindex this
repository.` if the configured encoder differs from the saved index. This includes
same-dimension models with different revisions or prompts. Captured source remains
readable under its existing index version until a replacement is activated.

An import whose enqueue transaction cannot be persisted returns HTTP 503 with
`Storage could not accept this indexing job.` and does not create an in-memory
repository/job. Storage errors during background indexing are reported through
the failed job; the old completed index stays available. Query encoding failures
continue to return HTTP 503 without replacing or invalidating the saved index.

One process owns the data directory. Workspace ownership mismatch, unsupported
metadata schema versions, or missing/corrupt active index data fail startup instead
of serving a partially restored index. Unreferenced candidate/obsolete versions
are cleaned after publication and during startup. Cleanup failure is logged and
retried later, while complete active versions are still validated and restored.

## Neural reranking

GET /api/ml/status reports encoder and optional reranker model, revision, dimension, active device and fallback (null until applicable). POST /api/search with rerank=true requires hybrid mode and NCE_RERANKER=qwen, otherwise 400. The optional ranking object contains method, device, model, revision, fallback, original_ranks and original_scores keyed by chunk ID, and elapsed_ms. A failed scorer returns the original hybrid list with an explicit fallback. Neural scores are relative. The pool covers at least the requested top_k up to 50, targeting 20 distinct symbols when available.

## Whole repository map

GET /api/repos/{repo_id}/map?index_version=… returns repo_id, index_version and state (pending, busy, failed, ready). Poll pending/busy. Ready includes method, build_ms, encoder and points with symbol and chunk IDs, symbol_name, file_path, inclusive lines, x, y, projected and cluster (-1 means ungrouped). No vectors or code are sent. retry=true rebuilds completed work. A stale version returns 409.

## Similar code

POST /api/similar accepts repo_id, index_version, symbol_id and optional top_k (1–50, default 8). Returns repo_id, index_version and results with score equal to symbol cosine similarity. Unknown symbol returns 404, stale index 409. No comparable vector yields an empty list.

## Ranking comparison

POST /api/compare accepts repo_id, index_version, query and optional top_k (default 10, maximum 50). Returns repo_id, index_version, columns mapping available lexical, dense, hybrid and neural methods to ranked SearchResult lists, unavailable mapping omitted modes to reasons, and timings in milliseconds (lexical, encoding, dense, fusion, neural, total as applicable). Reindex conflicts return 409.

## Adaptive ranking

POST /api/search accepts optional feedback and adaptive booleans (both false by default, hybrid only). Either returns an opaque session for 30 minutes or until capacity eviction (96 sessions). Adaptive opts into active weights, if present, and returns the profile ID. Fixed modes are unchanged. Feedback persists only after a vote. The order reflects the selected profile or refinement. The original retrieval scores retain their own scales.

POST /api/feedback accepts repo_id, index_version, session, symbol_id, label (+1 useful, -1 unhelpful, 0 undo). Returns order (symbol IDs) and votes (map). Stale or unknown impressions return 409. Votes are local, with no raw query or source in the training database. One eligible question needs both labels in one search. After 30 distinct groups with at least 24 training and six validation groups, then 10 more, training runs in the background.

GET /api/rankers?repo_id=…&index_version=… returns active ID or null, groups, votes and recent runs (id, parent, state, groups, created, metrics). Metrics include train and validation counts, eligible, current and candidate nDCG, agreement, evaluation ms and per_query nDCG. A ready candidate strictly improves judged nDCG without reducing pairwise agreement. POST /api/rankers accepts repo_id, index_version, expected (active ID or null), target (candidate ID, previously active ID or null for baseline rollback) and action activate or rollback. Returns refreshed status, or 409 on conflicts.

## Isolated ML demonstration

GET /api/ml/status also returns demo and learning booleans plus cuda (null or allocated_mib and peak_mib for the process). A missing feedback store leaves standard modes usable. Demo API requests require the X-NCE-Mode header set to demo, supplied by the demo Vite proxy. The ordinary server rejects mismatched demo requests with 409. This separates local modes and is not authentication.

POST /api/demo/replay exists only in the marked demo workspace. Send repo_id and index_version for the indexed sample. The response contains simulated=true, submitted and total question counts. Concurrent replay or an expired snapshot returns 409. Use the demo backend helper with --fresh for a new storage directory.
