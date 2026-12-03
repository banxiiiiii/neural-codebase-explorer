# Task 4.7 — Overlap and result grouping

Date: 2026-11-28  
State: Verified for the available-platform retrieval/storage path. Completed with
tasks 4.6–4.8 at the user's request.

## Focus and implementation

Prevent long symbols with several indexed fragments from filling the result list,
while preserving real winning source locations and useful class/method results.

Added `retrieval/grouping.py` with `select_hits(scored, top_k)`, independent of the
encoder, vector store, HTTP, and chunker. It sorts all scored chunks by descending
score, then file path, start line, and chunk ID, preserving existing dense tie order.
Selection keeps at most one result per repository/version/symbol and at most one
per exact repository/version/file/start/end range. It applies top-K after filtering,
so other symbols fill remaining slots when available. A symbol skipped because of
an identical range can still contribute a lower-ranked fragment with another range.

Classes and methods retain separate identities. Distinct nested/partially overlapping
ranges remain eligible because they can answer different navigation questions.
Only exact duplicate ranges collapse. No snippets are concatenated, no source lines
are fabricated, and no scores are aggregated. Search returns the winning fragment's
existing ID, score, code, and inclusive range. The complete file remains available
through the version-pinned source endpoint.

`DenseIndex.search` owns cosine scoring and delegates selection before constructing
the unchanged Section 6 response. Storage keeps all fragments/vectors; different
queries can select different fragments of the same symbol. Grouping applies to
restored indexes as a retrieval policy, without rewriting stored chunks. The batch's
v7 chunking bump belongs to diagnostic collection; grouping adds no chunk fields.
Future lexical/RRF implementations can reuse this selector after candidate scoring.

## Verification and limits

Four focused grouping tests cover best-fragment selection, backfilling, exact-range
duplicates, alternate fragments, class/method overlap, deterministic ties,
repository/version isolation, and exact winning snippet/range/cosine score through
`DenseIndex`. The long-symbol persistence test now verifies one displayed result
while both fragments remain stored, including after restart. The mixed-source
integration case checks unique result symbols and exact captured-source slices.

Batch checks: **110 ordinary backend passed, 8 POSIX skipped; 2 cached real Jina
passed; Ruff passed; 9 frontend passed; build passed**. See the
[integration report](phase-04-08-integration.md) for commands and remaining gates.

This policy favors symbol diversity; it can suppress another relevant location in
the same long symbol. The UI does not yet provide an expand-all-fragments control.
Class/method results may still overlap by design. This is a bounded exact-ranking
policy, not relevance evaluation or a benchmark improvement claim. No browser
acceptance was performed. Next feature increment: Phase 5 public Git import.
