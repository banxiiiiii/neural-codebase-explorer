# Neural Codebase Explorer · Final delivery report

Windows 11 · 2026-12-27

Neural Codebase Explorer indexes local folders, individual Python files, and public GitHub repositories. It supports offline dense search, BM25, and hybrid rank fusion. Search and source preview read the same completed snapshot, so a result opens the exact one-based, inclusive lines that were indexed. The default installation runs on loopback with local storage and no model download.

## Run the acceptance demo

Follow the [Windows setup and verification guide](cross-platform-development.md). From the project root, start backend and frontend in separate PowerShell terminals. Use the same scratch storage path in the backend terminal whenever you restart.

```powershell
# Backend terminal
$env:NCE_DATA_DIR = Join-Path (Get-Location) '.local/delivery-demo'
$env:NCE_EMBEDDING_BACKEND = 'offline'
$env:NCE_LLM_PROVIDER = 'disabled'
python dev.py backend

# Frontend terminal
python dev.py frontend
```

If setup used `--env`, pass the same option before `backend`. Open [the local app](http://127.0.0.1:5173).

1. Enter `sample_python_repo` under **Folder** and select **Index folder**. Wait for **Indexing: completed**.
2. Search for `normalize_inputs` in **Dense**, **BM25 lexical**, and **Hybrid**. Inspect each mode's results and server latency. **Compare** on the results workspace shows the available retrieval stages together. Each mode has its own score scale.
3. Use **Open source** on `normalize_inputs` in `forecast.py`. Lines 1 through 5 should be highlighted. Press **Esc** to close the preview and return focus to the opener.
4. Choose **File**, enter `sample_python_repo/forecast.py`, and select **Index file**. The resulting snapshot contains only `forecast.py`. The **GitHub** tab accepts a public repository URL.
5. Restart the backend with the same storage path, refresh the page, and repeat the search on the original folder index. **Explain indexed code** shows that explanations are disabled.

The [ML demo](ml-demo.md) provides a separate sample with prewritten simulated feedback, activation and rollback, and isolated experimental screens.

## Retrieval benchmark

The benchmark uses 60 queries over fixed commits of itsdangerous, schedule, and MarkupSafe. The Phase 11 source audit checked 75 relevance references and 556 indexed chunks. It added one supporting symbol to the next-run trace query and re-scored the saved predictions. All labels remain drafts.

| Method | Recall@5 | MRR@10 | nDCG@10 | Warm core p95 |
| --- | ---: | ---: | ---: | ---: |
| BM25 lexical | 0.6472 | 0.5008 | 0.5479 | 0.60 ms |
| Jina dense | 0.7889 | 0.6938 | 0.7328 | 194.81 ms |
| Hybrid RRF | 0.8264 | 0.7036 | 0.7331 | 196.97 ms |

Hybrid had the highest all-query Recall@5 in this run. Dense had the higher nDCG@10 on the 42-query test split (0.7236 versus 0.7158). The recorded timing measures warm core retrieval, including query encoding for dense and hybrid and excluding HTTP. Source-derived questions, overlapping symbols across splits, and the small corpus limit generalization. [Methodology and reproduction](../experiments/README.md) · [Rescored comparison](../experiments/results/phase11-source-audit/comparison.md)

## Implementation and attribution

| Workstream | Delivered |
| --- | --- |
| Backend and ingestion | FastAPI, bounded Python capture and parsing, background jobs, and durable SQLite/Qdrant snapshots |
| Search and ML | BM25, dense, RRF, benchmark tooling, intent routing, and optional feedback and retrieval experiments |
| Frontend and explanations | React import, search and source views, exploration and evaluation panels, and an optional local Ollama adapter |
| Shared verification | Windows setup, regression checks, phase reports, demo, and benchmark evidence |

The shared checkout records `banxi` as the commit author. Codex is the implementation and verification owner listed in the phase reports. The proposal assigns workstreams to three roles. The repository records no individual assignments for those roles. [Roadmap and ownership](../ROADMAP.md) · [Phase reports](phases/README.md)

## Presentation outline

1. **Problem and scope.** Show a Python search by behavior or symbol and explain the value of exact indexed source.
2. **Architecture.** Walk from bounded capture and parsing to atomic snapshot publication. Follow one version through retrieval and the source preview. [Architecture](architecture.md)
3. **Live demo.** Compare the three modes, open the highlighted lines, and show that the snapshot survives a backend restart.
4. **Measured results.** Use the benchmark table. Explain the Recall@5 and test-split nDCG tradeoff and the provisional labels.
5. **Delivery evidence.** Close with Windows verification, local-only operation, and the remaining optional model and desktop checks. [Phase 11 evidence](phases/phase-11-delivery.md)
