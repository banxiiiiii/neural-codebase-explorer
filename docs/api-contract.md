# API contract

The backend Pydantic models in `backend/app/schemas/` are the source of truth.
Run the API and open `/docs` for the generated OpenAPI contract.

| Method | Path | Section 14 behavior |
| --- | --- | --- |
| GET | `/api/health` | Process status and configured embedding backend ID |
| POST | `/api/repos` | Accepts `{"source_type":"local","source":"sample_python_repo"}`, returns `202` with `repo_id` and `job_id` |
| GET | `/api/repos` | Repository metadata, with a nullable active index version and source revision |
| GET | `/api/jobs/{job_id}` | Job status, progress from 0 to 1, and a nullable error |
| POST | `/api/search` | Ranked results from one repository's active index |
| GET | `/api/repos/{repo_id}/files` | Sorted list of captured repository-relative Python paths |
| GET | `/api/repos/{repo_id}/source?path=...&index_version=...` | Captured source text, relative path, version, and source revision |

Search example:

```json
{
  "repo_id": "<ID from import>",
  "query": "Where do we normalize inputs before forecasting?",
  "mode": "dense",
  "top_k": 10,
  "rerank": false
}
```

The response includes `repo_id`, `index_version`, the trimmed query, ranked
`results`, and `latency_ms`. Results carry the fields specified in Section 6.
Line numbers are one-based and inclusive. Scores are cosine similarities,
which are relative to the encoder and query. Dense is the default mode.
Lexical, hybrid, remote imports, and requests for reranking receive HTTP 400.

For local worktree imports, `commit_sha` carries a
`snapshot:<sha256>` revision for the captured Python files. The prefix
distinguishes this value from a Git commit SHA. Pass the search response's
`index_version` when opening a hit. If a newer snapshot has been activated,
the source endpoint returns HTTP 409 and the UI prompts the user to search
again. A repository with no completed index also returns HTTP 409 for search
and source reads.

Application errors use `{"detail":"message"}`. Request validation errors use
FastAPI's HTTP 422 response with a list of field errors in `detail`.
