# Phase 17 — Isolated ML demonstration

Owner: Codex · Windows 11

## Focus

Run a repeatable demonstration of repository exploration, feedback training, manual activation and rollback on Windows 11.

## Implementation and module responsibilities

The [Windows guide](../ml-demo.md) covers the launch, demonstration and recovery. Five original files in demo/workspace define 35 symbols. The 30 examples in demo/simulated.json prefer each helper over its dispatcher. They are intentionally synthetic.

dev.py assigns a separate folder, marker and port. Vite labels proxied requests according to the selected workspace. app/demo.py checks isolation before opening storage, restricts demo imports and replays votes through the ordinary search and feedback service. A fresh run rotates a pointer and preserves earlier folders. The normal API has no replay endpoint.

## Verification

`python dev.py --env .local/phase1-backend check` — 333 backend passed, 4 skipped, 5 deselected. Ruff passed. 34 frontend passed and production build passed. The ordinary demo test verified concurrent normal and demo isolation, the wrong proxy guard, a ready candidate on the offline encoder, manual activation, rollback and an empty fresh workspace. Each optional check below used local assets only.

- Cached CPU Jina with PyTorch 2.7.1+cpu on the 35-symbol demo indexed in 8.81 s including startup of the encoder. Ten warm hybrid requests with feedback gave median 73.33 ms and p95 115.34 ms (maximum of ten). Peak process working set was 3252 MiB. The query about normalization returned normalize_inputs first. Restart restored the same index and winning lines.
- UMAP and HDBSCAN produced three groups, 9.11 s to build, 2.03 ms for a cached test-client request and 11,621 bytes. Compilation time varies.
- The Windows launcher probe covers a blocked import, an explicit CPU selection and a successful probe in an injected test. In the live proxy run with `NCE_DEVICE=auto`, Windows Application Control blocked the local PyTorch CUDA 12.6 `c10.dll` (WinError 4551). The backend started with the original CPU environment. The status endpoint confirmed Jina inference on CPU. GPU execution remains unverified.
- The optional HTTP proxy test ran real local Vite and Uvicorn processes. The demo-only header was required. Cached CPU Jina retrieved both targets for all 30 questions. On the six withheld simulated pairs, baseline and candidate both achieved 1.0 agreement and judged nDCG. The run remained inconclusive and inactive. The project does not force promotion.
- A small randomly initialized Qwen3 model exercised the local tokenizer, truncation and scoring interface. No pretrained reranker weights were downloaded.

## Limitations

Simulated votes do not establish real retrieval gains. Manual browser acceptance and Phase 8 human review remain deferred.
