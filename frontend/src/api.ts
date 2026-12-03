export interface Repository {
  repo_id: string;
  source_type: "local" | "public_git";
  display_name: string;
  source: string;
  /** Durable index; changed encoder settings require reindexing for dense/hybrid. */
  active_index_version: string | null;
  commit_sha: string | null;
}

export interface IndexJob {
  job_id: string;
  repo_id: string;
  /** Nonterminal jobs interrupted by a restart are recovered as FAILED. */
  status: "QUEUED" | "CLONING" | "SCANNING" | "PARSING" | "EMBEDDING" |
    "INDEXING" | "COMPLETED" | "FAILED";
  progress: number | null;
  error: string | null;
}

export type SearchMode = "lexical" | "dense" | "hybrid";
export type AvailableSearchMode = SearchMode;

export interface SearchRequest {
  repo_id: string;
  query: string;
  /** Dense is the default; lexical is BM25; hybrid fuses their chunk ranks with RRF. */
  mode?: SearchMode;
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

export type ImportSourceType = "local" | "public_git";

interface ImportResponse {
  repo_id: string;
  job_id: string;
}

export interface ExplanationStatus {
  enabled: boolean; provider: string; model: string | null;
  source_destination: "none" | "ollama_loopback"; message: string;
}
export interface AskRequest {
  repo_id: string; question: string; mode?: SearchMode; top_k?: number; index_version?: string | null;
}
export interface Citation {
  chunk_id: string; file_path: string; symbol_name: string; commit_sha: string;
  start_line: number; end_line: number;
}
export interface AskResponse {
  repo_id: string; index_version: string; status: "answered" | "insufficient_evidence";
  answer: string; citations: Citation[];
}

export type ParserCode = "syntax_error" | "missing_syntax" | "definition_omitted" |
  "module_statement_omitted" | "line_omitted";
export type ScanCode = "hidden_entry" | "excluded_path" | "symlink" | "unsupported_language" |
  "sensitive_file" | "generated_file" | "oversized_file" | "binary_file" | "non_utf8" |
  "invalid_path" | "special_file" | "read_error" | "scan_limit" | "source_limit" | "unsupported_platform";
export interface ParserDiagnostic {
  code: ParserCode; file_path: string; message: string;
  start_line: number; end_line: number; symbol_name: string | null;
}
export interface ScanDiagnostic { code: ScanCode; file_path: string; message: string }
export interface ParserReport {
  records: ParserDiagnostic[]; counts: Partial<Record<ParserCode, number>>; truncated: boolean;
}
export interface ScanReport {
  records: ScanDiagnostic[]; counts: Partial<Record<ScanCode, number>>; truncated: boolean;
  accepted_files: number; accepted_bytes: number; complete: boolean;
}
export interface DiagnosticsResponse {
  scope: "snapshot" | "job"; repo_id: string; index_version: string | null;
  job_id: string | null; job_status: IndexJob["status"] | null;
  report: { scanner: ScanReport | null; parser: ParserReport | null } | null;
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
  explanationStatus: () => request<ExplanationStatus>("/explanations"),
  ask: (body: AskRequest) => post<AskResponse>("/ask", body),
  health: () => request<{ status: string; embedding_model: string }>("/health"),
  repositories: () => request<Repository[]>("/repos"),
  import: (source: string, sourceType: ImportSourceType = "local") =>
    post<ImportResponse>("/repos", { source_type: sourceType, source }),
  job: (id: string, signal?: AbortSignal) => request<IndexJob>(`/jobs/${encodeURIComponent(id)}`, { signal }),
  jobDiagnostics: (id: string) => request<DiagnosticsResponse>(`/jobs/${encodeURIComponent(id)}/diagnostics`),
  diagnostics: (repoId: string, indexVersion: string) => request<DiagnosticsResponse>(
    `/repos/${encodeURIComponent(repoId)}/diagnostics?` + new URLSearchParams({ index_version: indexVersion }),
  ),
  search: (body: SearchRequest) => post<SearchResponse>("/search", body),
  source: (repoId: string, filePath: string, indexVersion: string) =>
    request<SourceFile>(`/repos/${encodeURIComponent(repoId)}/source?` + new URLSearchParams({
      path: filePath, index_version: indexVersion,
    })),
};
