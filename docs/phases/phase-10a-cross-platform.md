# Increment 10A — Native Windows and cross-platform development

Date: 2026-11-29  
Owner: Codex  
State: Native Windows implementation and automated production-scanner/API checks pass.
Scope update (2026-12-19) — Final acceptance targets Windows 11. Linux and macOS
remain unverified and outside this delivery. Their existing CI jobs are unchanged.
Phase 11 retains Windows clean setup, browser, live provider and human review work.

## Focus and scope

The user requested running, editing, and rendering the same project on Windows,
Linux, and macOS. The frontend already uses cross-platform browser tooling. The
blocking component was the POSIX-only backend scanner. This separate increment
adds native Windows capture while retaining the existing POSIX implementation,
shared safety policy, and completed-snapshot contracts. WSL is no longer required
for ordinary Windows use. It adds development reload commands, not desktop installers
or a hosted cross-machine preview service.

No Section 6 fields, one-based inclusive source ranges, chunking version, storage
schema, ranking algorithm, embedding model, or frontend HTTP type changed. Native
source paths are returned as repository-relative slash-separated keys. Content remains
exact UTF-8 source, including CRLF. App code reloads during development; imported
repository edits still require explicit reindexing.

## Implementation and module responsibilities

| Module | Responsibility/interface |
| --- | --- |
| `ingestion/source_policy.py` | Shared file/byte/depth/entry limits, exclusions, decoding, `ScanLimits`, `ScanResult`, `SourceScanner`, and `ImportProblem`; no OS calls |
| `ingestion/file_scanner.py` | Existing public import facade and POSIX descriptor implementation; dispatches `scan_python_report` to the Windows adapter on `os.name == "nt"`; public names remain reexported |
| `ingestion/windows_handles.py` | Lazy standard-library ctypes bindings for read-only workspace/child handles, metadata, enumeration, final-path checks, bounded reads and cleanup; no policy, parser, storage, or code execution |
| `ingestion/windows_scanner.py` | Bounded traversal through the injected handle interface, shared policy, reparse/hidden handling, raw source capture and bounded reports |
| `tests/test_windows_scanner.py` | 24 cases covering pure Windows-name rules and actual Windows APIs, Unicode/CRLF, filtering, junctions, replacement races, limits, injected read failures, and cleanup |
| Existing API/Git/integration/scanner tests | Run real production journeys on Windows instead of skipping them for lack of POSIX calls; retain OS-specific primitive tests on their actual platforms |
| `dev.py` | `setup`, `doctor`, `backend`, `frontend`, and `check` with native Python environment/data defaults, Node checks and delegated existing tooling |
| `.github/workflows/ci.yml` | Backend and frontend matrices on Ubuntu, Windows, and macOS, with disabled generation/offline test defaults and helper lint |

Windows opens the local-drive workspace with reparse-open/backup-semantics flags,
inspects its disk/directory/reparse attributes and normalized final handle path,
and then traverses one child name at a time relative to held directory handles.
`NtCreateFile` uses existing-file/open-reparse/synchronous options; it does not
request file creation, write access, delete access, or the undocumented directory/
reparse flag combination. Directory metadata is enumerated through
`GetFileInformationByHandleEx`; the opened child's metadata is rechecked before
reading or traversing. Reads use the already opened file handle.

This avoids reconstructing absolute child paths after validation. A directory
replaced by a junction before opening is skipped; an already opened directory
renamed/replaced keeps its original handle for enumeration/child lookup. All
reparse entries use the existing `symlink` diagnostic code, so no API/type migration
is required. Hidden attributes augment the dot-prefix rule. Stream, traversal,
reserved device, and ambiguous alias components are rejected. The scanner records
ordinary per-entry failures and retains incomplete reports when limits abort capture.

`dev.py` stores Python environments in `.venv-<platform>` and defaults runtime data
to `.local/data-<platform>`, preserving prior `.local/data` untouched. Setup invokes
native venv/pip and `npm ci`; server commands reuse those environments with backend
reload/Vite hot updates. Checks explicitly disable model/network opt-ins and LLM
generation. Existing environments can be selected with `--env`. No dependency or
model is downloaded by ordinary server/check startup.

See [cross-platform development](../cross-platform-development.md) for exact commands,
operating-system dependency separation, and primary Microsoft API references.

## Verification and evidence

Actual environment: native Windows, Python 3.13.17 in `.local/phase1-backend`,
Node 24.22.3, existing packages. No WSL, OS component, model, API key, or new package
was installed. Ordinary tests used an injected offline embedder and fake network/
answer providers where applicable. Native source scanning itself was not mocked.

| Check | Actual outcome |
| --- | --- |
| Native fixture capture | `forecast.py` and `report.py` captured with original UTF-8 bytes; fixture README reported as unsupported language |
| Focused scanner/API/Git/lifecycle suite | 138 passed, 2 POSIX primitive cases skipped |
| Ordinary full backend suite with strict markers | 314 passed, 4 skipped, 2 pretrained deselected |
| `python dev.py --env .local/phase1-backend doctor` | Windows environment, npm, Node version and per-OS data directory reported successfully |
| `python dev.py --env .local/phase1-backend check` | End-to-end helper run: 314 backend passes, 4 skips, 2 deselected; backend/helper lint; 29 frontend passes; TypeScript/production build passed |
| `ruff check --config backend/pyproject.toml dev.py` | Passed |
| Markdown links and Git whitespace | Passed |

The four ordinary skips are two POSIX-only symlink/FIFO primitive tests and two
opt-in live GitHub checks. Real Windows local/API and simulated Git archive-to-native-
scanner integrations now run, including two-repository isolation, exact source,
failed/concurrent reindexing, replacement/version guards, persistence and restart.
The existing Starlette TestClient deprecation warning remains non-failing.

Native handle tests use temporary NTFS directory junctions without requiring symbolic-
link privileges. Cleanup removes junction objects themselves, never recursively
follows targets. A deterministic test replaces an enumerated directory with an
outside-workspace junction before open and confirms no target data is read. Another
renames an opened parent and replaces its old pathname, then confirms child reads
still return the original held directory's source. Unicode filenames with supplementary
characters and UTF-8/CRLF content are preserved. Windows hidden attributes, shared
filters, oversized/growing files, source/file/entry/depth caps, injected read failures,
and subsequent independent opens are covered.

An intermediate test expected LF after a Windows text write produced CRLF. The
fixture now writes explicit raw newlines; the implementation continues preserving
source bytes. An existing API assertion now uses the project's inclusive source
slice helper so Windows Git CRLF checkouts do not require newline normalization.
The ordinary full suite/helper run above passed; the updated API assertion was
also checked directly afterward. No browser or live generative-model check occurred.

## Remaining limitations

- Windows local-drive NTFS folders are verified. UNC shares, device/extended namespace
  workspace paths, cloud placeholders, reparse-backed mounts, arbitrary filesystem
  drivers, and other Windows architectures/filesystems are not certified. No weaker
  path-based fallback is used. ACL failures remain errors; privileges are not elevated.
- Linux/macOS capture code is retained and imports do not load Windows DLLs there.
  The three-OS CI configuration is not evidence of successful remote execution.
  Record clean Windows 11 setup in Phase 11.
- Shared Git source is portable; Python environments, `node_modules`, runtime
  databases and caches are OS-local. Use separate working copies for simultaneous
  Windows/Linux/macOS development. Shared-disk switching requires native frontend
  dependency installation again; runtime indexes must be rebuilt separately.
- Development hot reload does not replace imported source snapshots automatically.
  Source captures are bounded reads over time, not a multi-file filesystem transaction.
  Hard links are regular files under the same policy as POSIX.
- User browser/keyboard acceptance, human benchmark/answer review, and the live
  explanation-provider API/model check remain Phase 11 work. No new relevance,
  performance, model compatibility, or browser verification claim is made.

The additional increment is implemented. Next milestone remains **Phase 11 — final
delivery and deferred acceptance**, with native Windows use now available.

## Commit preparation verification — 2026-12-04

Frontend verification passed: `npm test` (29 tests) and `npm run build`.
Backend and development-helper Ruff checks also passed using
`.local/phase1-backend/Scripts/python.exe`.

The full helper check was attempted with both `.venv-windows` and the existing
`.local/phase1-backend` environment. Windows Application Control blocked the
former's Python executable and the latter's gRPC `cygrpc` native DLL, causing
11 collection errors. Retrying outside the sandbox produced the same DLL block.
This run does not reconfirm the earlier backend passes; rerun the complete suite
in an environment where the required native dependencies are permitted.

## Windows 11 recheck — 2026-12-19

`python dev.py --env .local/phase1-backend check` passed outside the sandbox
with the existing environment. The sandbox runs encountered long temporary
paths and failed to create test junctions. The native run passed 314 backend
tests including all 18 benchmark tests, with 4 skips and 2 deselections.
Both Ruff checks, 29 frontend tests, TypeScript and the production build passed.
This confirms the existing environment only. Clean setup remains open.
