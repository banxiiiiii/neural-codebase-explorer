# Phase 28 · Graph neural network

Codex · Stage B · Windows 11 · 2026-12-25

## Focus and implementation

Learn local code relationships on demand. Compare a GraphSAGE representation
with the original symbol embeddings and keep both distinct from confirmed
static links.

[GraphSAGE](../../backend/app/ml/graph_sage.py) uses NumPy on CPU.
It projects each symbol vector to 48 features using a fixed random seed and
appends five scaled structural metrics. One mean aggregation layer joins
the node and neighbor features. A learned projection with tanh gives 24
dimensions. The training objective is binary cross-entropy over dot products
for observed edges and sampled nonedges between connected nodes.

The sampler caps matched pairs at 1,024 and requires five. It holds out
one fifth, rounded down, and removes validation links before constructing
training neighborhoods. Agreement measures how often a held-out link has
higher cosine than its paired nonlink, counting ties as half. Only after
measurement does navigation restore all observed edges for aggregation.
[Routes](../../backend/app/exploration/routes.py) cache one trained result by
analysis identity under a lock. [Experiments](../../frontend/src/experiments.tsx)
displays both cosines and any direct relationship.

## Verification

The isolated offline API demo had 30 links and 30 matched pairs. Original
embeddings won **4/6** held-out comparisons and learned embeddings won **3/6**.
The graph model underperformed this baseline. Tests also cover the neighbor
mean, negative sampling, empty graphs, isolated symbols, repeatability,
version checks and presentation of a regression.

Windows 11 with Python 3.13.17. From the backend, the focused run
`python -m pytest tests/test_demo.py::test_isolated_demo tests/test_experiments.py tests/test_analysis.py -q -s`
passed all 19 tests. The combined root check
`python dev.py --env .local/phase1-backend check` passed outside the sandbox.
Backend 386 passed, 4 skipped (POSIX and opt-in network) and 5 deselected.
Both Ruff checks, 51 frontend tests, TypeScript and Vite build passed.
The existing Starlette TestClient warning remains. Browser acceptance,
human benchmark review and live explanation verification remain deferred.

## Limitations

This is a transductive experiment on static Python relationships. An absent
edge may be unresolved. Source text and node features can still encode
relationships. The six comparisons are provisional and too few to support
a deployment decision. The existing Graph view and retrieval remain unchanged.
