export interface Repository {
  repo_id: string;
  source_type: ImportSourceType;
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
export type AvailableSearchMode = SearchMode | "auto";

export interface SearchRequest {
  repo_id: string;
  query: string;
  /** Dense is the default; lexical is BM25; hybrid fuses their chunk ranks with RRF. */
  mode?: AvailableSearchMode;
  top_k?: number;
  rerank?: boolean;
  feedback?: boolean; adaptive?: boolean;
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

export interface ModelInfo {
  model: string | null; revision: string | null; device: string | null;
  dimension: number | null; fallback: string | null;
}
export interface ModelStatus { demo: boolean; learning: boolean; cuda: null | {allocated_mib:number;peak_mib:number}; encoder: ModelInfo; reranker: ModelInfo | null }
export interface Ranking {
  method: string; device?: string; model?: string; revision?: string; fallback?: string;
  original_ranks: Record<string, number>; original_scores: Record<string, number>; elapsed_ms: number;
}

export type QueryIntent = "exact_symbol" | "semantic" | "test_discovery" | "class_discovery" | "similarity";
export type IntentPrediction = { label: QueryIntent; score: number } | { label: "uncertain" };
export type Confidence = {
  state: "collecting" | "inconclusive" | "ready" | "unavailable";
  groups: number; train: number; validation: number; simulated: boolean;
  brier?: number; baseline?: number; estimates: Record<string, number>;
};
export type Suggestion = {symbol_id: string; reason: "uncertainty" | "disagreement" | "margin"};
export type Rationale = {
  method: SearchMode | "neural" | "adaptive"; total:number; original_rank?:number;
  contributions:{name:string;value:number}[];
};
export type RetrievalMetrics = {
  queries:number; recall_at_5:number; mrr_at_10:number; ndcg_at_10:number;
  latency_p50_ms:number; latency_p95_ms:number;
};
export type Report = {
  status:"PROVISIONAL_DRAFT_LABELS"; run:string; encoder:string;
  retrieval:Record<"all"|"dev"|"test",Record<SearchMode,RetrievalMetrics>>;
  intent:{labels:string[]; matrix:number[][]; count:number; accuracy:number; coverage:number;
    macro_f1:number; metrics:{precision:number; recall:number; f1:number}[]};
  runtime:{cpu_seconds:number;rss_mib:number|null;cuda:ModelStatus["cuda"]};
};

export interface SearchResponse {
  rationales?: Record<string,Rationale>;
  suggestion?: Suggestion;
  confidence?: Confidence;
  route?: {mode: SearchMode; reason: string};
  intent?: IntentPrediction;
  ranking?: Ranking;
  session?: string; profile?: number;
  repo_id: string;
  index_version: string;
  query: string;
  results: SearchResult[];
  latency_ms: number;
}

export type SourceRef = Pick<SearchResult, "symbol_id" | "symbol_name" | "chunk_id" | "file_path" | "start_line" | "end_line">;
export type MapPoint = SourceRef & { x: number; y: number; cluster: number; projected: boolean };
export type Scope = Pick<SearchResponse, "repo_id" | "index_version">;
export type CodeMap = Scope & ({state: "pending" | "busy" | "failed"} |
  {state: "ready"; points: MapPoint[]; method: string; encoder: string; build_ms: number});
export function scope({repo_id, index_version}: Scope) { return { repo_id, index_version }; }

export interface SourceFile {
  file_path: string;
  index_version: string;
  commit_sha: string;
  code: string;
}

export type LocalSourceType = "local" | "local_file";
export type ImportSourceType = LocalSourceType | "public_git";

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

export type Neighbors = Scope & { results: SearchResult[] };
type ScoredSymbol = {source: SourceRef; score: number};
export type GraphLink = ScoredSymbol & {relations: string[]; via: SourceRef | null};
export type Clone = ScoredSymbol & {syntax: number; operations: number; cosine: number};
export type Anomaly = ScoredSymbol & {differences: {metric:string; value:number; median:number}[]};
export type GraphResponse = Scope & {results: GraphLink[]};
export type LearnedGraph = Scope & {
  metrics: {edges: number; pairs: number; validation: number; baseline:number|null; learned:number|null};
  results: {source:SourceRef; cosine:number; baseline:number; relations:string[]}[];
};
export type ChangeType = "signature" | "behavior";
export type Impact = Scope & {
  count:number; results:{score:number; path:{relation:string;source:SourceRef}[]}[];
};
export type Trial = Scope & {baseline:SearchResult[];results:SearchResult[]};
export type Expansion = Trial & {terms:string[]; dense_seeds:number};
export type AdapterTrial = Trial & {
  training:number; validation:number; simulated:boolean; rank:number;
  state:"collecting"|"improved"|"inconclusive"; before:number|null; after:number|null;
};
export type CloneResponse = Scope & {eligible: boolean; results: Clone[]};
export type AnomalyResponse = Scope & {count:number; minimum:number; results: Anomaly[]};
export type Column = SearchMode | "neural";
export type Comparison = Scope & {
  columns: Partial<Record<Column, SearchResult[]>>;
  timings: Record<string,number>; unavailable: Partial<Record<Column,string>>;
};
export type Votes = {order:string[]; votes:Record<string,number>; suggestion?: Suggestion | null};
export type Evaluation = {ndcg:number; agreement:number; ms:number; per_query:number[]};
export type TrainingRun = {id:number; state:string; groups:number; parent:number|null; created:string;
  metrics:null|{train:number;validation:number;eligible:boolean;current:Evaluation;candidate:Evaluation}};
export type Profiles = {active:number|null; groups:number; votes:number; runs:TrainingRun[]};
export const api = {
  learnedGraph: (owner:Scope,symbol_id:string) =>
    post<LearnedGraph>("/graph/learned",{...scope(owner),symbol_id}),
  impact: (owner:Scope,symbol_id:string,change:ChangeType) =>
    post<Impact>("/impact",{...scope(owner),symbol_id,change}),
  expand: (data:SearchResponse,max_terms:number) =>
    post<Expansion>("/expand",{...scope(data),query:data.query,max_terms}),
  adapter: (data:SearchResponse) =>
    post<AdapterTrial>("/adapter",{...scope(data),query:data.query}),
  evaluation: () => request<Report>("/evaluation"),
  graph: (owner:Scope, symbol_id:string) => post<GraphResponse>("/graph",{...scope(owner),symbol_id}),
  clones: (owner:Scope, symbol_id:string) => post<CloneResponse>("/clones",{...scope(owner),symbol_id}),
  anomalies: (owner:Scope) => post<AnomalyResponse>("/anomalies",scope(owner)),
  replay: (data:Scope) => post<{simulated:boolean; submitted:number; total:number}>("/demo/replay",scope(data)),
  vote: (data:SearchResponse,symbol_id:string,label:number)=>post<Votes>("/feedback",
    {...scope(data),session:data.session,symbol_id,label}),
  profiles: (data:Scope)=>request<Profiles>("/rankers?"+new URLSearchParams(scope(data))),
  changeProfile: (data:Scope,expected:number|null,target:number|null,action:"activate"|"rollback")=>
    post<Profiles>("/rankers",{...scope(data),expected,target,action}),
  compare: (data: SearchResponse, top_k=10) => post<Comparison>("/compare",
    {...scope(data), query:data.query, top_k}),
  similar: (owner: Scope, symbol_id: string, top_k=8) =>
    post<Neighbors>("/similar", {...scope(owner), symbol_id, top_k}),
  map: (s: Scope, retry = false) => request<CodeMap>("/repos/" + encodeURIComponent(s.repo_id) +
    "/map?" + new URLSearchParams({ index_version: s.index_version, retry: String(retry) })),
  models: () => request<ModelStatus>("/ml/status"),
  explanationStatus: () => request<ExplanationStatus>("/explanations"),
  ask: (body: AskRequest) => post<AskResponse>("/ask", body),
  health: () => request<{ status: string; embedding_model: string }>("/health"),
  repositories: () => request<Repository[]>("/repos"),
  pick: (sourceType: LocalSourceType) => request<{ source: string | null }>("/imports/pick", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-NCE-Picker": "1" },
    body: JSON.stringify({ source_type: sourceType }),
  }),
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
