# BM25 lexical search

Choose **BM25 lexical** in the search form, or send `mode: "lexical"` to
`POST /api/search`. Dense remains the default. Both modes return the existing
Section 6 fields, one completed repository/version, and exact captured snippets.
The UI shows selected mode and server latency; changing modes clears old results
and source previews. Hybrid combines dense and BM25 candidates; see
[hybrid search](hybrid-search.md).

Try `normalize_inputs`, `forecast.py`, or `normalize inputs` on the sample corpus.
BM25 matches actual indexed terms. It does not infer synonyms or semantic similarity.

## Searchable text and tokenization

Each BM25 document is exactly one stored chunk's `embedding_text`, the same text
given to document embedding. It includes bounded structural context and original
chunk source. Paths, qualified names, signatures, and imports enter through that
existing context, including its clipping limits; they are not separate weighted
fields. All fragments remain candidates, including overlapping class/method chunks.

Policy `python-bm25-v1` uses one tokenizer for documents and queries:

1. Normalize Unicode with NFKC, find Unicode word runs, and case-fold terms.
2. Preserve the whole identifier, including underscores.
3. Add snake-case parts, ASCII camel/acronym boundaries, and letter/digit parts.
4. Keep each derived term once per original occurrence. Repeated occurrences still
   contribute term frequency. Runs consisting only of underscores are ignored.
5. Treat punctuation, path separators, and dots as word boundaries. No stemming,
   stopword removal, phrase syntax, substring matching, or query operators apply.

Examples:

| Text | Terms |
| --- | --- |
| `normalize_inputs` | `normalize_inputs`, `normalize`, `inputs` |
| `normalizeInputs` | `normalizeinputs`, `normalize`, `inputs` |
| `HTTPServer2` | `httpserver2`, `http`, `server`, `2` |
| `forecast_config.py` | `forecast_config`, `forecast`, `config`, `py` |
| `__init__` | `__init__`, `init` |

Matching is OR-style over unique query terms. A whole identifier's rare term can
increase its rank, while known components can also match other chunks. Therefore
an unknown whole identifier is not an exact-filter request: one of its parts may
still match source or context labels. A query with no matching terms, or only
punctuation, returns no results. Blank queries still receive API validation errors.

## Scoring and grouping

The implementation uses exact BM25 with fixed `k1=1.5`, `b=0.75`:

```text
idf(t) = ln(1 + (N - df(t) + 0.5) / (df(t) + 0.5))
score(q,d) = sum over unique matching query terms t:
    idf(t) * tf(t,d) * (k1 + 1)
    / (tf(t,d) + k1 * (1 - b + b * length(d) / average_length))
```

`N`, document frequency, and mean length are computed over every chunk in that
snapshot before result grouping. Lengths count expanded tokenizer terms. The
positive log-IDF convention is also documented by
[Apache Lucene](https://lucene.apache.org/core/10_3_1/core/org/apache/lucene/search/similarities/BM25Similarity.html#idf(long,long));
this implementation has its own explicit parameters/tokenizer and does not claim
Lucene byte-for-byte score compatibility. Hand-calculated tests verify the formula.

Only positive matching scores enter shared selection. Sort order is descending
score, file path, start line, then chunk ID. Select at most one result per symbol
and exact source range, and apply top-K after filtering. Other symbols fill slots
when available. Distinct class/method overlaps remain eligible. Every winning
fragment keeps its original ID, code, commit, and inclusive source range.

BM25 scores can exceed 1 and are not comparable to cosine or future RRF scores.
Repeated query terms do not amplify scores. Query-term contributions are accumulated
in sorted order for deterministic floating-point results. No-match results are not
filled with unrelated chunks. Empty/term-free indexes return an empty result list.

## Persistence and lifecycle

`Snapshot.__post_init__` builds the immutable lexical index from `dense.chunks` for
new and restored snapshots. Startup rebuilds its lengths/postings from saved text,
without worktree reads, network access, or embedding calls. There is no second
disk index, storage migration, active pointer, or source-version boundary. Existing
snapshots gain lexical search without reimport or changed chunking versions/IDs.

The lexical policy is versioned in code, rather than stored as another snapshot
representation. An installed policy update will rebuild rankings on the same saved
chunks at restart. Future benchmark runs must record this policy version, parameters,
and runtime; Unicode normalization tables come from the installed Python version.

Lexical queries bypass the query encoder, its lock, and the saved-encoder compatibility
guard. Dense/hybrid requests still require compatible settings. Indexing still follows
the dense embedding/publication pipeline, and startup still validates the complete
SQLite/Qdrant store. This phase does not add lexical-only ingestion or recovery
from missing vectors.

Queries use one completed snapshot reference. Pending/failed reindexing leaves
the previous lexical index and captured source available. Successful publication
switches both together. Source/diagnostic requests with old versions return 409
after replacement. Public Git imports keep the actual commit in both modes;
internal previews and external commit links remain unchanged.

## Checks and remaining work

Run README checks and `python -m pytest tests/test_lexical.py`. Tests cover the
formula, term frequency/length effects, tokenization, ties, grouping, no matches,
source ranges, encoder independence, restart, reindex/failure/concurrent reads,
repository/version isolation, and real split symbols. The public-import test also
checks lexical commit consistency and restoration through its controlled transport.

No retrieval-quality or performance improvement is claimed. Corpus labeling and
comparisons belong to Phase 8. Shared selectors and tokenizer modules can support
the implemented BM25/dense candidate fusion. POSIX production scanner checks and deferred
user browser acceptance remain separately tracked.
