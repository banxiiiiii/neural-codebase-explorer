# Phase 12 — Neural reranking

Owner: Codex · Windows 11

## Focus

Enable optional joint query and code scoring after hybrid retrieval.

## Implementation and module responsibilities

`retrieval/service.py` captures the grouped shortlist. `ml/runtime.py` serializes heavy work and retries on CPU. `ml/reranker.py` scores bounded pairs with [Qwen3](https://huggingface.co/Qwen/Qwen3-Reranker-0.6B). Actual devices are runtime state, separate from the canonical legacy float32 CPU recipe. The React controls show original and current rank.

## Verification

`python dev.py --env .local/phase1-backend check` — 319 backend passed, 4 skipped, 2 deselected. Ruff passed. 29 frontend passed and production build passed. Two additional existing Jina pretrained tests passed with HF_HUB_OFFLINE=1 and cached weights on CPU. Injected scores and device failures exercise candidate truncation and fallback.

## Limitations

Qwen weights are not cached. Live reranker latency and ranking quality remain unverified.
