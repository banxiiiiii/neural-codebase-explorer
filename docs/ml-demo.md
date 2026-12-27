# Windows 11 ML demonstration

Use the demo for the first walkthrough. Its labels are simulated. The normal workspace, demo and Phase 8 benchmark have independent data and purposes.

## Setup

This checkout has a development environment under `.local/phase1-backend` and a local Jina model cache. From the repository root in PowerShell, run the first command in one terminal and the second in another.

```powershell
python dev.py --env .local/phase1-backend --demo --cached-ml backend
python dev.py --demo frontend
```

Open [the demo](http://127.0.0.1:5177) and confirm the **Demo workspace** banner. The demo Vite proxy points to loopback port 8017. The server checks its dedicated mode header. Normal development uses 5173 and 8000. Running just one backend at a time reduces peak memory usage.

For a fresh checkout, use `python dev.py setup` once. Install map dependencies in the selected environment, then start the offline demo.

```powershell
.venv-windows/Scripts/python.exe -m pip install -e "./backend[analytics]"
python dev.py --demo backend
```

Use the same frontend command. Offline mode uses deterministic token hashing and real feedback training. Without analytics, the map shows an index layout. For Jina on a clean installation, follow [embedding validation](embedding-validation.md) to install the model dependencies and explicitly populate the cache. Use `--cached-ml` after setup. The flag selects the existing `.local/models` directory and disables network model loading. Switching encoders requires indexing the sample again.

## Choosing the training example

**To demonstrate manual activation** on this machine, stop the demo backend and run `python dev.py --env .local/phase1-backend --demo --fresh backend` without `--cached-ml`. Leave `NCE_EMBEDDING_BACKEND` unset. The offline token encoder and the learned ranking model are separate components. This path produced a ready candidate in the automated test.

**To demonstrate semantic retrieval**, use the cached Jina command above. In the CPU trial, Jina already chose the preferred helper on all six simulated validation pairs. The candidate tied the baseline. The dashboard correctly kept it inactive. Do not expect an Activate button on an inconclusive run.

## Walkthrough

1. Click **Index sample**. The server reads five original Python files in `demo/workspace/sample_python_repo` as data. Leave the repository selected and choose **Hybrid**.
2. Search for “Where do we normalize inputs before forecasting?” Open `normalize_inputs`, verify the highlighted implementation in `prepare_features.py`, and close the preview with Escape.
3. In **Map**, check that the selected function has a distinct ring. Hover or use the keyboard list. Try another query. The highlights change on the same layout. Initial UMAP compilation may take several seconds. A failed projection offers retry. Proximity and colors describe the embedding space, not Python calls.
4. Use **Similar** to follow a related function. Each preview uses a real fragment from the same snapshot. Go to **Compare** and open a rank to see the winning fragment for that method. Timing includes shared stages. A dash means outside the displayed list. Unavailable methods have a reason.
5. With local feedback enabled, choose **Useful** and **Not useful** on distinct hits for the same question. Watch the order change and undo both votes. These actions use the displayed candidates. Ordinary clicks never create labels.
6. Under **Models**, choose **Replay simulated feedback** once. The sample has 30 questions, each preferring the helper that performs a calculation over its dispatcher. The simulator searches and votes using the regular learning service. It reports missing pairs. Extra replays do not create more unique questions.
7. Inspect the candidate when training finishes. Compare validation counts, judged nDCG, pair agreement and per-query values. The system needs 24 training groups and six validation groups initially. New runs normally need ten more groups. An inconclusive run cannot be activated. Simulated labels show the mechanics and cannot establish quality on a real codebase.
8. For a ready model, click **Activate**, then **Use activated ranker when available** and search again. Try “In prepare_features, which helper can standardize observations before forecasting?” Confirm the displayed profile ID. The comparison columns remain fixed baselines. Return to **Models** to roll back or restore the baseline.
9. Stop the demo backend before resetting. Start it again with `--fresh` alongside `--demo`. Refresh the frontend. This allocates an empty marked directory under `.local/demo-runs`. Prior demo runs remain on disk. No normal index or model is deleted. To return to regular use, start both services without `--demo` and use port 5173.

## Stage B experiments

Use the offline training demonstration above. After indexing the sample and
searching for “Where do we normalize inputs before forecasting?”, select
`normalize_inputs`, open **Experiments** and use the method selector.

1. Run **GraphSAGE**. Compare link preference on the held-out pairs and
   inspect the links for each suggestion. A learned neighbor may have no
   direct static relationship.
2. Choose **Change impact** and trace a signature change. The dictionary
   reference points to `prepare_features`. Open a step to review the source.
3. Run **Query expansion** with the three-term default. The offline check
   selected `normalize_inputs`, `features` and `prepare`. Compare both lists.
4. In **Models**, replay simulated feedback. Search for “Where are features
   centered?” and select **Experiments → Embedding adapter → Train and compare**.
   A fresh demo replay supplies 24 training and six validation groups.
   The preview is temporary. Rerun after changing your votes.

The automated offline check measured 4/6 original versus 3/6 learned graph
comparisons, and 4/6 original versus 6/6 adapted vote preferences. The two
tasks use different pairs. These small simulated results cannot establish
general retrieval quality. Cached Jina and user repositories can differ.

## Device and optional reranker

The application retains the original embedding recipe across compatible CPU and CUDA execution. **Models** shows the actual device after inference and PyTorch memory when available. `NCE_DEVICE=auto` selects CUDA when usable. A CUDA failure retries the operation on CPU. `--cached-ml` first tests the optional local runtime in a separate process. If import or a small GPU allocation fails or times out, the launcher retains the base Python environment. On this machine Windows Application Control blocked `c10.dll` (WinError 4551), and the demo automatically used CPU Jina. Set `$env:NCE_DEVICE="cpu"` to skip the probe.

For a Windows CPython 3.13 development environment already using Torch 2.7.1 CPU, an optional matching [PyTorch CUDA 12.6 wheel](https://pytorch.org/get-started/previous-versions/) can live under `.local/cuda-runtime`. The device driver and Python ABI must match. The following command downloads a large runtime and is only for a new, empty target.

```powershell
.venv-windows/Scripts/python.exe -m pip install --target .local/cuda-runtime --no-deps --only-binary=:all: --index-url https://download.pytorch.org/whl/cu126 torch==2.7.1+cu126
```

`--cached-ml` uses that runtime only after the probe succeeds. It does not install a system driver. For a standard CUDA-enabled environment, omit the separate target.

[Qwen3-Reranker-0.6B](https://huggingface.co/Qwen/Qwen3-Reranker-0.6B) is an optional experiment. Review its model card first. To explicitly opt in, run the following in the activated model environment from `backend/` before launching the backend. It downloads pinned model and tokenizer files only.

```powershell
python -c "from app.ml.reranker import QwenReranker as Q; from huggingface_hub import snapshot_download; snapshot_download(Q.model_id, revision=Q.revision, cache_dir='../.local/models', allow_patterns=['*.json','*.safetensors','*.txt','*.model'])"
$env:NCE_RERANKER="qwen"
```

Return to the project root and launch with `--cached-ml`. In **Hybrid**, enable **Neural reranking**. The response reports original hybrid ranks, scoring time and any fallback. Missing weights or failed scoring leave the hybrid order in place. Compare total query cost on the same hardware before deciding to keep it enabled. Changing the reranker revision selects a separate feedback profile. Remove the environment setting to disable it.

## Recovery and checks

- A 409 means the selected snapshot, learning session or expected profile has changed. Search again or refresh **Models**. A profile may only be activated for the compatible configuration that produced it.
- Repositories, training samples and numeric rankers live in local state. Explicit votes persist in `learning.sqlite3`. A local digest groups repeated questions. The feedback log omits raw queries and code. Undo updates the stored label but does not undo a completed training run. Use rollback to change the active ranker.
- Run the [ordinary checks](../README.md#checks) first. The optional tests below use cached Jina and the analytics packages. The proxy smoke test reserves 5177 and 8017, starts both services with isolated state and stops them afterwards. Stop any existing demo first.

```powershell
$env:HF_HUB_OFFLINE="1"
$env:HF_HUB_CACHE=(Resolve-Path .local/models).Path
$env:SENTENCE_TRANSFORMERS_HOME=$env:HF_HUB_CACHE
$env:OMP_NUM_THREADS="4"
$env:NCE_TEST_ML="1"
$env:NCE_TEST_PROXY="1"
$env:NCE_DEVICE="cpu"
Set-Location backend
../.local/phase1-backend/Scripts/python.exe -m pytest tests/test_ml_smoke.py tests/test_demo_proxy.py -q -s
```

The proxy test can exercise the automatic probe with `NCE_DEVICE` set to `auto`. For a direct GPU check on a machine with a working CUDA installation, set `NCE_DEVICE` to `cuda` and include the compatible CUDA runtime in `PYTHONPATH` before starting pytest. The device smoke test requires actual CUDA execution when requested, restores the index on CPU and compares the query vector and leading source fragment. Use a separate terminal to avoid altering your ordinary shell environment.
