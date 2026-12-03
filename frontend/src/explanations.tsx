import { useEffect, useRef, useState } from "react";
import { api } from "./api.js";
import type { AskResponse, ExplanationStatus, SearchMode } from "./api.js";
import { SourcePreview } from "./source-preview.js";

export function AnswerView({ response, onOpen }: { response: AskResponse; onOpen: (index: number) => void }) {
  return <div>
    <p style={{ whiteSpace: "pre-wrap" }}>{response.answer}</p>
    {response.citations.map((citation, index) => <p key={`${citation.chunk_id}-${citation.start_line}-${citation.end_line}`}>
      <button type="button" className="secondary" onClick={() => onOpen(index)}>
        [{index + 1}] {citation.file_path} · L{citation.start_line}–{citation.end_line}
      </button>
    </p>)}
  </div>;
}

export function ExplanationPanel({ repoId, indexVersion, question, mode }: {
  repoId: string; indexVersion: string | null | undefined; question: string; mode: SearchMode;
}) {
  const [capability, setCapability] = useState<ExplanationStatus>();
  const [capabilityError, setCapabilityError] = useState("");
  const [response, setResponse] = useState<AskResponse>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [preview, setPreview] = useState<{ chunk_id: string; code: string; file_path: string; start_line: number; end_line: number }>();
  const sourceOpener = useRef<HTMLElement | null>(null);
  const [loadingSource, setLoadingSource] = useState(false);
  const generation = useRef(0);
  const sourceRequest = useRef(0);
  useEffect(() => {
    let current = true;
    api.explanationStatus().then((value) => { if (current) setCapability(value); })
      .catch(() => { if (current) setCapabilityError("Explanation availability could not be checked. Search remains usable."); });
    return () => { current = false; generation.current++; sourceRequest.current++; };
  }, []);
  useEffect(() => {
    generation.current++; sourceRequest.current++;
    setResponse(undefined); setPreview(undefined); setBusy(false); setLoadingSource(false); setError("");
  }, [repoId, indexVersion, question, mode]);

  async function ask() {
    const request = ++generation.current;
    sourceRequest.current++;
    setBusy(true); setError(""); setResponse(undefined); setPreview(undefined); setLoadingSource(false);
    try {
      const result = await api.ask({ repo_id: repoId, question: question.trim(), mode,
        index_version: indexVersion ?? undefined });
      if (request === generation.current) setResponse(result);
    } catch (error) {
      if (request === generation.current) setError(error instanceof Error ? error.message : "Explanation failed.");
    } finally {
      if (request === generation.current) setBusy(false);
    }
  }
  async function open(index: number) {
    if (!response) return;
    sourceOpener.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const request = ++sourceRequest.current;
    const citation = response.citations[index];
    setError(""); setPreview(undefined); setLoadingSource(true);
    try {
      const file = await api.source(response.repo_id, citation.file_path, response.index_version);
      if (request === sourceRequest.current) setPreview({ code: file.code, ...citation });
    } catch (error) {
      if (request === sourceRequest.current) setError(error instanceof Error ? error.message : "Source unavailable.");
    } finally {
      if (request === sourceRequest.current) setLoadingSource(false);
    }
  }
  return <section className="explanations" aria-label="Code explanations">
    <h2>Explain indexed code</h2>
    <p>{capability?.message ?? (capabilityError || "Checking explanation availability…")}</p>
    {capability?.enabled && <>
      <p>Uses the question and search mode above. Model-generated explanations can be wrong; inspect the cited source.</p>
      <button type="button" disabled={busy || !repoId || !question.trim()} onClick={ask}>
        {busy ? "Generating…" : "Explain"}
      </button>
    </>}
    {error && <p role="alert">{error}</p>}
    {response && <AnswerView response={response} onOpen={open} />}
    {busy && <p role="status">Generating an explanation…</p>}
    {loadingSource && <p role="status">Loading cited source…</p>}
    {preview && <SourcePreview result={preview} file={preview} onClose={() => {
      sourceRequest.current++; setPreview(undefined);
      if (sourceOpener.current?.isConnected) sourceOpener.current.focus();
    }} />}
  </section>;
}
