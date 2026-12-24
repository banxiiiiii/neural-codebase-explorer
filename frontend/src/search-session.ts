import type { SourceRef, Scope, SearchRequest, SearchResponse, SearchResult, SourceFile } from "./api.js";

export interface SearchTransport {
  search(request: SearchRequest): Promise<SearchResponse>;
  source(repoId: string, filePath: string, indexVersion: string): Promise<SourceFile>;
}
export interface SearchState {
  searching: boolean;
  response?: SearchResponse;
  mode?: SearchRequest["mode"];
  preview?: { result: SourceRef; file?: SourceFile };
  error: string;
}
const message = (error: unknown) => error instanceof Error ? error.message : "Unexpected error.";

/** Own asynchronous search/source state independently of rendering and import jobs. */
export class SearchSession {
  private state: SearchState = { searching: false, error: "" };
  private listeners = new Set<() => void>();
  private generation = 0;
  private sourceGeneration = 0;
  constructor(private transport: SearchTransport) {}

  getSnapshot = () => this.state;
  subscribe = (listener: () => void) => {
    this.listeners.add(listener);
    return () => { this.listeners.delete(listener); };
  };
  private publish(state: SearchState) {
    this.state = state;
    this.listeners.forEach((listener) => listener());
  }
  reset = () => {
    this.generation++; this.sourceGeneration++;
    this.publish({ searching: false, error: "" });
  };
  async search(request: SearchRequest) {
    this.reset();
    const generation = this.generation;
    this.publish({ searching: true, error: "", mode: request.mode ?? "dense" });
    try {
      const response = await this.transport.search(request);
      if (generation === this.generation) this.publish({
        searching: false, response, mode: request.mode ?? "dense", error: "",
      });
    } catch (error) {
      if (generation === this.generation) this.publish({ searching: false, error: message(error) });
    }
  }
  async open(result: SearchResult) {
    const response = this.state.response;
    if (!response || !response.results.includes(result)) return;
    return this.openLinked(response, response, result);
  }
  async openLinked(response: SearchResponse, owner: Scope, result: SourceRef) {
    if (response !== this.state.response || response.repo_id !== owner.repo_id ||
      response.index_version !== owner.index_version) return;
    const generation = ++this.sourceGeneration;
    this.publish({ ...this.state, preview: { result }, error: "" });
    try {
      const file = await this.transport.source(response.repo_id, result.file_path, response.index_version);
      if (file.index_version !== response.index_version || file.file_path !== result.file_path)
        throw new Error("The index changed. Run your search again.");
      if (generation === this.sourceGeneration) this.publish({ ...this.state, preview: { result, file } });
    } catch (error) {
      if (generation === this.sourceGeneration) this.publish({ ...this.state, preview: undefined, error: message(error) });
    }
  }
  closeSource = () => {
    this.sourceGeneration++;
    this.publish({ ...this.state, preview: undefined });
  };
}
