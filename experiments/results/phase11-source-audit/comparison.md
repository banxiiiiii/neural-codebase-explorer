# Retrieval comparison

**PROVISIONAL_DRAFT_LABELS**

Draft-label scores are diagnostic only; no human-verified benchmark claim is made.

Encoder: `jinaai/jina-code-embeddings-0.5b` at `4db235132dafbe56a8b9c5f59b59795ecf58a4a7`.
Pretrained Jina inference used the recorded model configuration.

Macro averages over the same symbol judgments. Latency is warm core retrieval, including query encoding for dense/hybrid; HTTP is excluded.

| Split | Mode | Queries | Recall@5 | MRR@10 | nDCG@10 | p50 ms | p95 ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| all | lexical | 60 | 0.6472 | 0.5008 | 0.5479 | 0.36 | 0.60 |
| all | dense | 60 | 0.7889 | 0.6938 | 0.7328 | 171.73 | 194.81 |
| all | hybrid | 60 | 0.8264 | 0.7036 | 0.7331 | 170.66 | 196.97 |
| dev | lexical | 18 | 0.7500 | 0.6144 | 0.6464 | 0.37 | 0.66 |
| dev | dense | 18 | 0.8333 | 0.7069 | 0.7543 | 171.22 | 195.83 |
| dev | hybrid | 18 | 0.8889 | 0.7080 | 0.7734 | 171.46 | 196.91 |
| test | lexical | 42 | 0.6032 | 0.4521 | 0.5057 | 0.35 | 0.56 |
| test | dense | 42 | 0.7698 | 0.6882 | 0.7236 | 171.90 | 193.36 |
| test | hybrid | 42 | 0.7996 | 0.7016 | 0.7158 | 170.40 | 197.69 |
