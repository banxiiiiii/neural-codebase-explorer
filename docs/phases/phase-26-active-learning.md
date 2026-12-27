# Phase 26 · Active learning

Codex · Stage A · Windows 11 · 2026-12-25

## Focus and implementation

Prioritize one explicit human judgment at a time in an existing local
feedback session. Leave the user free to inspect, vote or dismiss.

[Selection](../../backend/app/learning/active.py) excludes voted symbols
and prefers the estimated useful vote nearest 0.5. Without estimates it
uses the biggest absolute difference between reciprocal BM25 and Dense
chunk ranks. If these agree, it uses the narrowest hybrid score margin.
Ties retain session order. A single result without a usable signal can
receive no suggestion.

[Learning](../../backend/app/learning/service.py) provides the initial
suggestion and updates it after a vote or undo. Only explicit votes use the
existing persistence and background training path. The [Explorer](../../frontend/src/explorer.tsx)
renders the reason beside the result. Dismiss is local to the current
result set and writes no label. Activation and rollback remain explicit.

## Verification

Tests exercise all three selection strategies, voted item exclusion,
exhaustion, undo, the isolated replay and unchanged vote counts after
additional searches. The UI test verifies a dismissible review prompt.

The combined Windows 11 check `python dev.py --env .local/phase1-backend check`
passed outside the sandbox with Python 3.13.17. Backend 375 passed, 4 skipped
(POSIX and opt-in public network) and 5 deselected. Both Ruff checks, all 46
frontend tests, TypeScript and Vite build passed. The existing Starlette
TestClient warning remains. Browser acceptance, human benchmark review and
live explanation-provider checks remain deferred.

## Limitations

Selection is restricted to the displayed pool. The prompt can bias future
feedback. Real improvements in labeling efficiency require an independent
comparison against other sampling strategies. There is no unattended voting.
