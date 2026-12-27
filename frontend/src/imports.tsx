import { useState, type FormEvent } from "react";
import { api, type ImportSourceType } from "./api.js";

const choices = [
  ["local", "Folder", "M2 6a2 2 0 0 1 2-2h5l3 3h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2ZM2 10h20"],
  ["local_file", "File", "M5 3h9l5 5v13H5ZM13 3v6h6M9 13h6m-6 4h4"],
  ["public_git", "GitHub", "M10 13a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-2 2m3 6a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l2-2"],
] as const;

export function RepositoryImportForm({ sourceType, source, disabled, onType, onSource, onSubmit }: {
  sourceType: ImportSourceType;
  source: string;
  disabled: boolean;
  onType: (type: ImportSourceType) => void;
  onSource: (source: string) => void;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
}) {
  const remote = sourceType === "public_git";
  const file = sourceType === "local_file";
  const [picking, setPicking] = useState(false);
  const [error, setError] = useState("");
  const busy = disabled || picking;

  async function browse() {
    if (sourceType === "public_git") return;
    setError("");
    setPicking(true);
    try {
      const { source } = await api.pick(sourceType);
      if (source !== null) onSource(source);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Enter a workspace path manually.");
    } finally {
      setPicking(false);
    }
  }

  return <form className="import-form" onSubmit={onSubmit}>
    <div className="import-kinds" role="group" aria-label="Import from">
      {choices.map(([type, label, icon]) =>
        <button key={type} type="button" disabled={busy} aria-pressed={sourceType === type}
          onClick={() => { setError(""); onType(type); }}>
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
            strokeWidth="1.65" strokeLinejoin="round" strokeLinecap="round" aria-hidden="true">
            <path d={icon} />
          </svg>
          {label}
        </button>)}
    </div>
    {!remote && <button className="browse" type="button" onClick={browse} disabled={busy}>
      {picking ? "Choosing…" : file ? "Choose Python file…" : "Choose folder…"}
    </button>}
    <label htmlFor="path">{remote ? "Public GitHub HTTPS URL" : file ? "File path" : "Folder path"}</label>
    <input id="path" type={remote ? "url" : "text"} value={source} maxLength={4096}
      aria-describedby="import-help" spellCheck={false} disabled={busy} required
      onChange={(event) => { setError(""); onSource(event.target.value); }}
      placeholder={remote ? "https://github.com/owner/repo" : file ? "src/main.py" : "sample_python_repo"} />
    <p id="import-help">{remote ? "Paste a public repository link to import its default branch."
      : file ? "Index one .py file in your workspace." : "Index Python files in a workspace folder."}</p>
    {error && <p role="alert" className="error">{error}</p>}
    <button disabled={busy || !source.trim()}>{remote ? "Import repository" : file ? "Index file" : "Index folder"}</button>
  </form>;
}
