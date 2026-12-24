# Phase reports

[跨阶段中文实现详解与验证记录](../implementation.zh-CN.md)

Write a report for every phase worked on, including partially completed work.
Update the report and [roadmap](../../ROADMAP.md) as evidence changes.

| Phase | Report | State |
| --- | --- | --- |
| 1. Baseline verification | [Phase 1](phase-01-baseline.md) | Implemented; POSIX verification pending; user browser acceptance deferred |
| 2. Pretrained embeddings | [Phase 2](phase-02-embeddings.md) | Verified complete for local CPU feasibility |
| 3. Persistent storage | [Phase 3](phase-03-storage.md) | Verified complete for portable persistence/recovery |
| 4.1. Class chunks | [Task 4.1](phase-04-01-classes.md) | Verified complete; next task 4.2 |
| 4.2. Module chunks | [Task 4.2](phase-04-02-modules.md) | Verified complete; next task 4.3 |
| 4.3. Source splitting | [Task 4.3](phase-04-03-splitting.md) | Verified complete; next task 4.4 |
| 4.4. Embedding context | [Task 4.4](phase-04-04-context.md) | Verified complete; next task 4.5 |
| 4.5. Parser diagnostics | [Task 4.5](phase-04-05-diagnostics.md) | Verified complete internally; reporting integration is 4.6 |
| 4.6. Scanner and saved diagnostics | [Task 4.6](phase-04-06-reporting.md) | Implemented; portable checks pass; production scanner verification pending |
| 4.7. Result grouping | [Task 4.7](phase-04-07-grouping.md) | Verified with deterministic selection, dense ranking, and stored fragments |
| 4.8. Integration checkpoint | [Task 4.8](phase-04-08-integration.md) | Phase 4 feature work complete; POSIX/user browser gates remain |
| 5. Public Git imports | [Phase 5](phase-05-public-git.md) | Implemented; portable and live acquisition checks pass; POSIX/browser acceptance pending |
| 6. BM25 lexical retrieval | [Phase 6](phase-06-lexical.md) | Verified complete for portable retrieval/snapshot lifecycle; application POSIX/browser gates remain |
| 7. Hybrid RRF retrieval | [Phase 7](phase-07-hybrid.md) | Verified complete for portable fusion/snapshot lifecycle; application POSIX/browser gates remain |
| 8. Retrieval benchmark | [Phase 8](phase-08-benchmark.md) | Engineering/provisional measured run implemented; 60-query human review deferred by user |
| 9. Optional explanations | [Phase 9](phase-09-explanations.md) | Engineering and injected-provider checks complete; disabled by default; live model and human answer review pending |
| 10. Integration and hardening | [Phase 10](phase-10-hardening.md) | Engineering/portable checks pass; supported-host CI execution and deferred browser/provider/human acceptance remain in Phase 11 |
| 10A. Native cross-platform support | [Increment 10A](phase-10a-cross-platform.md) | Native Windows capture, junction/race safety, API lifecycle, helper checks and frontend build pass; Linux/macOS outside Windows acceptance |
| 12. Reranking | [Phase 12](phase-12-reranking.md) | Optional scoring implemented, pretrained Qwen pending |
| 13. Repository map | [Phase 13](phase-13-map.md) | Full demo projection and caching tested |
| 14. Similar code | [Phase 14](phase-14-similar.md) | Versioned neighbors and preview tests pass |
| 15. Comparison | [Phase 15](phase-15-comparison.md) | Shared-stage parity and partial responses tested |
| 16. Feedback | [Phase 16](phase-16-learning.md) | Training, validation, activation and rollback tested |
| 17. Isolated demo | [Phase 17](phase-17-demo.md) | HTTP proxy and isolation tested, user acceptance pending |

Each report must describe:

1. Focus and intended acceptance criteria.
2. What changed and how it is implemented.
3. Module responsibilities and interfaces.
4. Verification commands, environment, actual outcomes, and skipped checks.
5. Known limitations and the concrete work needed to finish.

Keep implementation existence separate from successful execution. A skipped
integration test is pending verification, not evidence that the integration works.
