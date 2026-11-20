export interface Repository {
  repo_id: string;
  source_type: "local" | "public_git";
  display_name: string;
  source: string;
  active_index_version: string | null;
  commit_sha: string | null;
}

export interface IndexJob {
  job_id: string;
  repo_id: string;
  status: "QUEUED" | "CLONING" | "SCANNING" | "PARSING" | "EMBEDDING" |
    "INDEXING" | "COMPLETED" | "FAILED";
  progress: number | null;
  error: string | null;
}

export interface SearchRequest {
  repo_id: string;
  query: string;
  mode?: "lexical" | "dense" | "hybrid";
  top_k?: number;
  rerank?: boolean;
}

export interface SearchResult {
  chunk_id: string;
  symbol_id: string;
  file_path: string;
  symbol_name: string;
  commit_sha: string;
  start_line: number;
  end_line: number;
  code: string;
  score: number;
}

export interface SearchResponse {
  repo_id: string;
  index_version: string;
  query: string;
  results: SearchResult[];
  latency_ms: number;
}

export interface SourceFile {
  file_path: string;
  index_version: string;
  commit_sha: string;
  code: string;
}

interface ImportResponse {
  repo_id: string;
  job_id: string;
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, options);
  } catch {
    throw new Error("Could not reach the Explorer API.");
  }
  const payload = await response.json().catch(() => null);
  if (!response.ok || payload === null) {
    const detail = payload?.detail;
    throw new Error(typeof detail === "string" ? detail : `API request failed (${response.status}).`);
  }
  return payload as T;
}

function post<T>(path: string, body: object): Promise<T> {
  return request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export const api = {
  health: () => request<{ status: string; embedding_model: string }>("/health"),
  repositories: () => request<Repository[]>("/repos"),
  import: (source: string) => post<ImportResponse>("/repos", { source_type: "local", source }),
  job: (id: string) => request<IndexJob>(`/jobs/${encodeURIComponent(id)}`),
  search: (body: SearchRequest) => post<SearchResponse>("/search", body),
  source: (repoId: string, filePath: string, indexVersion: string) =>
    request<SourceFile>(`/repos/${encodeURIComponent(repoId)}/source?` + new URLSearchParams({
      path: filePath, index_version: indexVersion,
    })),
};
