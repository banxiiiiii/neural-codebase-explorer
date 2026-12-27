import { StrictMode, useEffect, useRef, useState, useSyncExternalStore } from "react";
import type { FormEvent } from "react";
import { createRoot } from "react-dom/client";
import { api } from "./api.js";
import type { AvailableSearchMode, ImportSourceType, IndexJob, Repository, SearchResult } from "./api.js";
import { modeLabel, QueryIntentSummary, SearchControls } from "./search-controls.js";
import { RepositoryImportForm } from "./imports.js";
import { ResultCard } from "./results.js";
import { SearchSession } from "./search-session.js";
import { monitorIndexJob } from "./indexing.js";
import { SourcePreview } from "./source-preview.js";
import { DiagnosticsPanel } from "./diagnostics.js";
import { ExplanationPanel } from "./explanations.js";
import type { DiagnosticsResponse } from "./api.js";
import "./style.css";
import { Explorer } from "./explorer.js";
import { EvaluationDashboard } from "./evaluation.js";
import "./evaluation.css";
import "./explorer.css";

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

function message(error: unknown) {
  return error instanceof Error ? error.message : "Unexpected error.";
}

function App() {
  const [learning, setLearning] = useState(false);
  const [feedback, setFeedback] = useState(true);
  const [adaptive, setAdaptive] = useState(false);
  const [demo, setDemo] = useState(false);
  const [neural, setNeural] = useState(false);
  const [canRank, setCanRank] = useState(false);
  const [model, setModel] = useState("");
  const [repositories, setRepositories] = useState<Repository[]>([]);
  const [repoId, setRepoId] = useState("");
  const [sources, setSources] = useState<Record<ImportSourceType, string>>({
    local: "sample_python_repo", local_file: "", public_git: "",
  });
  const [sourceType, setSourceType] = useState<ImportSourceType>("local");
  const [query, setQuery] = useState(SAMPLE_QUERY);
  const [searchMode, setSearchMode] = useState<AvailableSearchMode>("dense");
  useEffect(() => {
    let current = true;
    api.models().then(status => {
      if (!current) return;
      setCanRank(!!status.reranker);
      setDemo(status.demo);
      setLearning(status.learning);
      if (status.demo) setSearchMode("hybrid");
    }).catch(() => {});
    return () => { current = false; };
  }, []);
  const [job, setJob] = useState<IndexJob>();
  const [importing, setImporting] = useState(false);
  const [session] = useState(() => new SearchSession(api));
  const { searching, response, preview, error: searchError, mode: resultMode } = useSyncExternalStore(session.subscribe, session.getSnapshot);
  const [error, setError] = useState("");
  const [snapshotDiagnostics, setSnapshotDiagnostics] = useState<DiagnosticsResponse>();
  const [jobDiagnostics, setJobDiagnostics] = useState<DiagnosticsResponse>();
  const [diagnosticsError, setDiagnosticsError] = useState("");
  const [jobDetailsError, setJobDetailsError] = useState("");
  const sourceOpener = useRef<HTMLElement | null>(null);
  const importRequest = useRef<AbortController | null>(null);
  const [refresh, setRefresh] = useState(0);
  const [loadingRepositories, setLoadingRepositories] = useState(true);
  const active = repositories.filter((repo) => repo.active_index_version !== null);
  const detailsVersion = response?.repo_id === repoId ? response.index_version
    : repositories.find((repo) => repo.repo_id === repoId)?.active_index_version;

  useEffect(() => {
    let current = true;
    setSnapshotDiagnostics(undefined);
    setDiagnosticsError("");
    if (repoId && detailsVersion) {
      api.diagnostics(repoId, detailsVersion).then((details) => {
        if (current) setSnapshotDiagnostics(details);
      }).catch((err: unknown) => { if (current) setDiagnosticsError(message(err)); });
    }
    return () => { current = false; };
  }, [repoId, detailsVersion]);

  useEffect(() => {
    let mounted = true;
    setLoadingRepositories(true); setError("");
    api.health().then((health) => { if (mounted) setModel(health.embedding_model); }).catch(() => {});
    api.repositories().then((repos) => {
      if (!mounted) return;
      setRepositories(repos);
      setRepoId((previous) => repos.some((repo) => repo.repo_id === previous && repo.active_index_version)
        ? previous : repos.find((repo) => repo.active_index_version)?.repo_id ?? "");
    }).catch((error: unknown) => { if (mounted) setError(message(error)); })
      .finally(() => { if (mounted) setLoadingRepositories(false); });
    return () => { mounted = false; };
  }, [refresh]);

  useEffect(() => () => { session.reset(); importRequest.current?.abort(); }, [session]);

  function clearResults() {
    session.reset();
  }

  async function importRepository(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const control = new AbortController();
    importRequest.current?.abort(); importRequest.current = control;
    setImporting(true); clearResults();
    setError("");
    setJob(undefined);
    setJobDiagnostics(undefined);
    setJobDetailsError("");
    try {
      const imported = await api.import(sources[sourceType].trim(), sourceType);
      control.signal.throwIfAborted();
      setJob({ ...imported, status: "QUEUED", progress: 0, error: null });
      await trackJob(imported.job_id, control.signal);
    } catch (err) {
      if (!control.signal.aborted) setError(message(err));
    } finally {
      if (!control.signal.aborted) setImporting(false);
    }
  }

  async function trackJob(jobId: string, signal: AbortSignal) {
    const state = await monitorIndexJob(jobId, api.job, setJob, signal);
    try {
      const details = await api.jobDiagnostics(jobId);
      signal.throwIfAborted();
      setJobDiagnostics(details);
    } catch (err) {
      if (!signal.aborted) setJobDetailsError(message(err));
    }
    signal.throwIfAborted();
    if (state.status === "FAILED") throw new Error(state.error ?? "Indexing failed.");
    const repos = await api.repositories();
    signal.throwIfAborted();
    setRepositories(repos);
    setRepoId(state.repo_id);
    clearResults();
  }

  async function resumeJob() {
    if (!job) return;
    const control = new AbortController();
    importRequest.current?.abort(); importRequest.current = control;
    setImporting(true); setError(""); setJobDetailsError("");
    try {
      await trackJob(job.job_id, control.signal);
    } catch (err) {
      if (!control.signal.aborted) setError(message(err));
    } finally {
      if (!control.signal.aborted) setImporting(false);
    }
  }

  async function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!repoId || !query.trim()) return;
    setError("");
    await session.search({ repo_id: repoId, query: query.trim(), mode: searchMode,
      feedback: searchMode==="hybrid" && learning && feedback, adaptive: searchMode==="hybrid" && learning && feedback && adaptive,
      rerank: searchMode === "hybrid" && neural });
  }

  async function openSource(result: SearchResult) {
    sourceOpener.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    await session.open(result);
  }
  function closeSource() {
    session.closeSource();
    if (sourceOpener.current?.isConnected) sourceOpener.current.focus();
  }

  return (
    <main className="workspace">
      {demo && <div className="demo-banner">Demo workspace · Simulated feedback · Isolated models</div>}
      <header className="masthead">
        <div>
          <p className="eyebrow">Python repository search</p>
          <h1>Neural Codebase Explorer</h1>
        </div>
        {model && <p className="mode">{model === "offline-feature-hash" ? "Offline demo encoder" : model}</p>}
      </header>
      <EvaluationDashboard key={repoId + ":" + detailsVersion} demo={demo}
        scope={repoId && detailsVersion ? {repo_id:repoId,index_version:detailsVersion} : undefined} />
      <div className="layout">
        <aside className="panel">
          <h2>Repository</h2>
          {demo ? <form onSubmit={importRepository}>
            <p>Forecast lab · Local Python sample</p>
            <button disabled={importing || searching}>Index sample</button>
          </form> : <RepositoryImportForm sourceType={sourceType} source={sources[sourceType]}
            disabled={importing || searching} onType={type => { setError(""); setSourceType(type); }}
            onSource={value => { setError(""); setSources(prev => ({ ...prev, [sourceType]: value })); }}
            onSubmit={importRepository} />}
          <div className="job" role="status">
            {importing && !job && "Starting import…"}
            {job && <><span>Indexing: {job.status.toLowerCase()}</span>
              {job.progress !== null && <progress aria-label="Indexing progress" value={job.progress} max={1} />}
            </>}
          </div>
          {job && !importing && !["COMPLETED", "FAILED"].includes(job.status) && <>
            <p>Live status updates stopped. The backend job may still be running.</p>
            <button type="button" className="secondary" onClick={resumeJob}>Check indexing status</button>
          </>}
          {jobDiagnostics && <DiagnosticsPanel response={jobDiagnostics} />}
          {jobDetailsError && <p role="alert">Indexing details: {jobDetailsError}</p>}
          <label htmlFor="repo">Search repository</label>
          <select id="repo" value={repoId} disabled={searching || !active.length}
            onChange={(event) => { setRepoId(event.target.value); clearResults(); }}>
            <option value="">Select an index</option>
            {active.map((repo) => <option key={repo.repo_id} value={repo.repo_id}>{repo.source}</option>)}
          </select>
          <button type="button" className="secondary refresh" disabled={importing || searching || loadingRepositories}
            onClick={() => { clearResults(); setRefresh((value) => value + 1); }}>Refresh repositories</button>
          {loadingRepositories && <p role="status">Loading repositories…</p>}
          {!loadingRepositories && !active.length && <p>No completed indexes yet. Import a Python repository to begin.</p>}
        </aside>
        <section className="panel search-panel" aria-label="Code search">
          <h2>Search code</h2>
          <SearchControls query={query} mode={searchMode} onQuery={(value) => { clearResults(); setQuery(value); }}
            disabled={searching || !repoId} onSubmit={search}
            onMode={(mode) => { setSearchMode(mode); clearResults(); }} />
          {searchMode === "hybrid" && <label className="option">
            <input type="checkbox" disabled={!canRank || searching} checked={neural}
              onChange={e => { setNeural(e.target.checked); clearResults(); }} />
            Neural reranking · {canRank ? "Experimental" : "Configure Qwen to enable"}
          </label>}
          {searchMode==="hybrid" && learning && <>
            <label className="option"><input type="checkbox" checked={feedback} disabled={searching}
              onChange={e=>{setFeedback(e.target.checked);clearResults();}}/>Enable local feedback · Save explicit votes</label>
            <label className="option"><input type="checkbox" checked={feedback && adaptive} disabled={!feedback || searching}
              onChange={e=>{setAdaptive(e.target.checked); clearResults();}}/>Use activated ranker when available</label>
          </>}
          {error && <p className="error" role="alert">{error}</p>}
          {searchError && <p className="error" role="alert">{searchError}</p>}
          {importing && repoId && <p role="status">Indexing continues in the background. Searches use the last completed index.</p>}
          {snapshotDiagnostics?.repo_id === repoId && snapshotDiagnostics.index_version === detailsVersion
            && <DiagnosticsPanel response={snapshotDiagnostics} />}
          {diagnosticsError && <p role="alert">Index details: {diagnosticsError}</p>}
          {searching && <p role="status">Searching…</p>}
          {!repoId && !searching && <div className="results">
            <h2>Example result</h2>
            <ResultCard result={EXAMPLE} />
          </div>}
          {response && <div className="results" aria-live="polite">
            <h2>{response.results.length ? `${response.results.length} results` : "No results"}</h2>
            <p>{modeLabel(resultMode ?? "dense")} · {response.latency_ms.toFixed(1)} ms · {response.query}</p>
            {response.route && <p className="caption">Auto selected <strong>{modeLabel(response.route.mode)}</strong>. {response.route.reason}</p>}
            {response.intent && <QueryIntentSummary intent={response.intent} automatic={!!response.route} />}
            {!response.results.length && <p>Try a function name, a filename, different wording, or another search mode.</p>}
            {response.session && <p>{response.profile ? "Learned ranker #"+response.profile : "Baseline order"} · Votes refine this search immediately.</p>}
            {response.ranking && <p>{response.ranking.method} · {response.ranking.device} · {response.ranking.elapsed_ms.toFixed(1)} ms {response.ranking.fallback}</p>}
            <Explorer key={response.index_version + response.query} data={response}
              repository={repositories.find(repo => repo.repo_id === response.repo_id)}
              open={openSource} linked={(owner, result) => {
                sourceOpener.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
                void session.openLinked(response, owner, result);
              }} />
          </div>}
          {preview && <SourcePreview {...preview} onClose={closeSource} />}
          {searchMode === "auto" ? response?.route &&
            <ExplanationPanel repoId={repoId} indexVersion={detailsVersion} question={query} mode={response.route.mode} />
            : <ExplanationPanel repoId={repoId} indexVersion={detailsVersion} question={query} mode={searchMode} />}
        </section>
      </div>
    </main>
  );
}

createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);
