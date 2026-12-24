# Integration, recovery, and operational limits

Phase 10 strengthens lifecycle consistency and UI recovery. Increment 10A adds
native Windows capture and shared [cross-platform development](cross-platform-development.md).
Earlier Windows/WSL limitations in phase reports describe their original checkpoints.
The required application
remains a single-process, local, read-only Python search tool. Live explanation API/model
verification is explicitly scheduled for **Phase 11**, alongside user browser acceptance
and human review. No LLM key/service is needed for the following automated checks.

## Working through interruptions

- **While indexing:** an already completed repository remains searchable in all
  three modes. Search/source requests retain their completed snapshot. A new
  repository without a completed index cannot be searched yet. The UI permits
  searches of existing indexes while imports run in the background.
- **Import accepted, polling interrupted:** the UI retains the accepted job ID,
  shows the last known status, and offers **Check indexing status**. This resumes
  polling that job; it does not submit another import. Closing the view stops its
  poll requests, not the backend job. After a full page reload, use **Refresh
  repositories** to discover completed indexes; an interrupted backend job after
  server restart must be retried by importing again.
- **Backend temporarily unavailable:** existing field/error messages stay visible;
  refresh the repository list or resume the known job when the server returns.
  Repository loading is independent of optional health/model-ID display. A network
  request has no new application-wide time limit; aborting polling on unmount is
  supported, but it is not a general HTTP rate/timeout policy.
- **Failed reindex:** the previous completed index, captured source, and saved
  diagnostics remain active. Failed-attempt diagnostics stay separate. Retrying an
  unchanged successful import reuses its version/vectors; a failed attempt does
  not activate partial data.
- **Changed query/mode/repository:** earlier search/source responses and errors
  cannot restore discarded results. Results show the submitted query/mode. Empty
  results suggest trying identifiers, filenames, alternate wording, or another mode.
- **Index changed after search/answer:** source and diagnostics requests with an old
  version return 409. Refresh repositories and rerun the search or explanation;
  never substitute the newest source underneath an older result.
- **Keyboard source preview:** opening loaded source focuses its labelled preview.
  Tab reaches a scrollable code region, the highlighted range is labelled, and
  Escape or **Close source** returns focus to the opening button when it still
  exists. Search results and explanation citations share the preview component.
  Actual keyboard/screen-reader behavior is still part of user acceptance.
- **Corrupt saved snapshot:** startup fails when source/chunk identity, range,
  text, hash, or uniqueness validation fails. Preserve a backup before investigation;
  use a fresh data directory and reimport trusted source if rebuilding is chosen.
  There is no automatic repair or schema migration for inconsistent content.

## Enforced limits

| Boundary | Current limit/behavior |
| --- | --- |
| Processes/storage | One owner per data directory; workspace ownership checked |
| Repositories/jobs | 8 repositories, one indexing worker, one pending job per repository, 32 retained jobs |
| JSON API intake | 65,536 bytes inclusive per `/api/` POST; actual bytes counted before parsing; 413 on overflow |
| Search request | 1000-character query, top_k 1–50; all modes use one completed repository snapshot |
| Local capture | 500 accepted Python files, 128 KiB/file, 4 MiB accepted UTF-8 source, 10,000 traversed entries, depth 32 |
| Public GitHub acquisition | 32 MiB download, 64 MiB unpacked, 10,000 entries, depth 32, 60-second deadline; pinned public commit only |
| Chunks | At most 2000 per completed index; fragments up to 80 physical lines/4096 UTF-8 bytes; oversized lines omitted with diagnostics |
| Diagnostics | Bounded samples plus uncapped event counts within the scan limits; report completeness/truncation explicit |
| Explanation | Disabled by default; up to 8 hits, 24,000-byte evidence JSON; provider-specific limits in [explanations](explanations.md) |

The POST limit bounds retained application input, not connection count, server-level
buffering, slow clients, authentication, or internet exposure. Bind to loopback and
follow the local-user scope. Source exclusion is not comprehensive secret scanning.
Captured code stays data: no imports, hooks, dependency installation, or execution.
Limits protect a small local workload and do not establish production multi-user scale.

## Performance and optional scope decisions

Existing [Phase 8 measurements](../experiments/results/provisional-jina/evaluation/comparison.md)
over 556 chunks show warm core retrieval p50 about 0.36 ms for lexical, 171.73 ms
for dense, and 170.66 ms for hybrid. HTTP is excluded. Labels/results stay provisional;
these timing observations are not a relevance-quality endorsement. They identify
query encoding as the dominant measured cost compared with lexical retrieval.
This increment changes no ranking policy, model, candidate window, or benchmark label.
No speedup or scale claim is made. Further model/CPU tuning requires a concrete target
and new measurements; it is deferred instead of adding an unmeasured optimization.

[Experimental reranking and the isolated demo](ml-demo.md) are available on Windows 11.
Alternate chunking ablations, new languages, hosted generation,
and distributed storage remain separate future increments. Required delivery and
acceptance take priority; these optional experiments do not become Phase 11 blockers.

## Automated verification and final acceptance

Run the [README checks](../README.md#checks). The full ordinary backend suite includes:

```sh
# From backend/, within the existing dev environment
python -m pytest tests/test_integration.py -q
```

The lifecycle journey imports two original repositories, compares all retrieval modes,
opens exact source, checks isolation/no source execution, repeats an unchanged import,
searches while a reindex is blocked, verifies failure rollback/attempt diagnostics,
publishes a replacement, rejects stale source/diagnostics, and restarts from durable
storage after deleting a worktree file. A portable capture variant runs on Windows;
a separate variant uses the real production scanner on native Windows and POSIX. Other checks inject
source corruption, quota failures, oversized JSON, and streamed-body length deception.
Frontend tests exercise asynchronous request ownership and cancellation, job recovery,
and accessible escaped source markup without a browser.

CI runs ordinary backend and frontend checks on Ubuntu, Windows, and macOS, with
offline embeddings and disabled generation. Production journeys use each OS's native
scanner. Windows capture and lifecycle are verified locally without WSL. A configured
job does not establish a successful remote run. Windows 11 is the acceptance target. No OS installation was attempted.

Phase 11 must record supported-host/CI results, clean onboarding, user browser and
keyboard acceptance, human benchmark/answer review, and the deferred live provider
API/model check when a model is explicitly configured. Keep generative explanations
disabled and their live check pending while no suitable model is available. See
[Phase 10 evidence](phases/phase-10-hardening.md) and the [roadmap](../ROADMAP.md).
