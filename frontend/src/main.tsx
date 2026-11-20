import { StrictMode, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { createRoot } from "react-dom/client";
import { api } from "./api.js";
import type { IndexJob, Repository, SearchResponse, SearchResult, SourceFile } from "./api.js";
import { CodeLines, ResultCard } from "./results.js";
import "./style.css";

const SAMPLE_QUERY = "Where do we normalize inputs before forecasting?";
const EXAMPLE: SearchResult = {
  chunk_id: "example",
  symbol_id: "example",
  symbol_name: "normalize_inputs",
  file_path: "forecast.py",
  start_line: 1,
  end_line: 5,
  commit_sha: "example",
  score: 0,
  code: [
    "def normalize_inputs(values, mean, scale):",
    '    """Normalize inputs before forecasting using the training mean and scale."""',
    "    if scale == 0:",
    '        raise ValueError("Scale must be nonzero.")',
    "    return [(value - mean) / scale for value in values]",
  ].join("\n"),
};

type Preview = { result: SearchResult; file?: SourceFile };

function message(error: unknown) {
  return error instanceof Error ? error.message : "Unexpected error.";
}

function App() {
  const [model, setModel] = useState("");
  const [repositories, setRepositories] = useState<Repository[]>([]);
  const [repoId, setRepoId] = useState("");
  const [path, setPath] = useState("sample_python_repo");
  const [query, setQuery] = useState(SAMPLE_QUERY);
  const [job, setJob] = useState<IndexJob>();
  const [importing, setImporting] = useState(false);
  const [searching, setSearching] = useState(false);
  const [response, setResponse] = useState<SearchResponse>();
  const [preview, setPreview] = useState<Preview>();
  const [error, setError] = useState("");
  const previewRequest = useRef(0);
  const previewPanel = useRef<HTMLElement>(null);
  const previewId = preview?.result.chunk_id;
  const active = repositories.filter((repo) => repo.active_index_version !== null);

  useEffect(() => {
    if (previewId) previewPanel.current?.scrollIntoView({ block: "nearest" });
  }, [previewId]);

  useEffect(() => {
    let mounted = true;
    Promise.all([api.health(), api.repositories()]).then(([health, repos]) => {
      if (!mounted) return;
      setModel(health.embedding_model);
      setRepositories(repos);
      setRepoId(repos.find((repo) => repo.active_index_version)?.repo_id ?? "");
    }).catch((err: unknown) => { if (mounted) setError(message(err)); });
    return () => { mounted = false; };
  }, []);

  function clearResults() {
    previewRequest.current++;
    setPreview(undefined);
    setResponse(undefined);
  }

  async function importRepository(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setImporting(true);
    setError("");
    setJob(undefined);
    try {
      const imported = await api.import(path.trim());
      let state = await api.job(imported.job_id);
      setJob(state);
      while (state.status !== "COMPLETED" && state.status !== "FAILED") {
        await new Promise((resolve) => setTimeout(resolve, 350));
        state = await api.job(imported.job_id);
        setJob(state);
      }
      if (state.status === "FAILED") throw new Error(state.error ?? "Indexing failed.");
      setRepositories(await api.repositories());
      setRepoId(imported.repo_id);
      clearResults();
    } catch (err) {
      setError(message(err));
    } finally {
      setImporting(false);
    }
  }

  async function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!repoId || !query.trim()) return;
    setSearching(true);
    setError("");
    clearResults();
    try {
      setResponse(await api.search({ repo_id: repoId, query: query.trim(), mode: "dense" }));
    } catch (err) {
      setError(message(err));
    } finally {
      setSearching(false);
    }
  }

  async function openSource(result: SearchResult) {
    if (!response) return;
    const request = ++previewRequest.current;
    setPreview({ result });
    setError("");
    try {
      const file = await api.source(response.repo_id, result.file_path, response.index_version);
      if (request === previewRequest.current) setPreview({ result, file });
    } catch (err) {
      if (request === previewRequest.current) {
        setPreview(undefined);
        setError(message(err));
      }
    }
  }

  return (
    <main className="workspace">
      <header className="masthead">
        <div>
          <p className="eyebrow">Python repository search</p>
          <h1>Neural Codebase Explorer</h1>
        </div>
        {model && <p className="mode">{model === "offline-feature-hash" ? "Offline demo encoder" : model}</p>}
      </header>
      <div className="layout">
        <aside className="panel">
          <h2>Repository</h2>
          <form onSubmit={importRepository}>
            <label htmlFor="path">Folder in the allowed workspace</label>
            <input id="path" value={path} maxLength={4096} onChange={(event) => setPath(event.target.value)} />
            <button disabled={importing || searching || !path.trim()}>Index folder</button>
          </form>
          <div className="job" role="status">
            {importing && !job && "Starting import…"}
            {job && <><span>Indexing: {job.status.toLowerCase()}</span>
              {job.progress !== null && <progress aria-label="Indexing progress" value={job.progress} max={1} />}
            </>}
          </div>
          <label htmlFor="repo">Search repository</label>
          <select id="repo" value={repoId} disabled={importing || searching || !active.length}
            onChange={(event) => { setRepoId(event.target.value); clearResults(); }}>
            <option value="">Select an indexed folder</option>
            {active.map((repo) => <option key={repo.repo_id} value={repo.repo_id}>{repo.source}</option>)}
          </select>
        </aside>
        <section className="panel search-panel" aria-label="Code search">
          <h2>Search code</h2>
          <form className="search-form" onSubmit={search}>
            <div>
              <label htmlFor="query">What are you looking for?</label>
              <input type="search" id="query" value={query} maxLength={1000}
                onChange={(event) => setQuery(event.target.value)} />
            </div>
            <button disabled={importing || searching || !repoId || !query.trim()}>Search</button>
          </form>
          {error && <p className="error" role="alert">{error}</p>}
          {searching && <p role="status">Searching…</p>}
          {!repoId && !searching && <div className="results">
            <h2>Example result</h2>
            <ResultCard result={EXAMPLE} />
          </div>}
          {response && <div className="results">
            <h2>{response.results.length ? `${response.results.length} results` : "No results"}</h2>
            {response.results.map((result) => <ResultCard key={result.chunk_id} result={result} onOpen={openSource} />)}
          </div>}
          {preview && <section ref={previewPanel} className="preview" aria-label="Indexed source">
            <header className="result-header">
              <h2>{preview.result.file_path}</h2>
              <button type="button" className="secondary"
                onClick={() => { previewRequest.current++; setPreview(undefined); }}>Close source</button>
            </header>
            {preview.file
              ? <CodeLines code={preview.file.code} highlight={preview.result} />
              : <p role="status">Loading source…</p>}
          </section>}
        </section>
      </div>
    </main>
  );
}

createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);
