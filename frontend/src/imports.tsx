import type { FormEvent } from "react";
import type { ImportSourceType } from "./api.js";

export function RepositoryImportForm({ sourceType, source, disabled, onType, onSource, onSubmit }: {
  sourceType: ImportSourceType;
  source: string;
  disabled: boolean;
  onType: (type: ImportSourceType) => void;
  onSource: (source: string) => void;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
}) {
  const remote = sourceType === "public_git";
  return <form onSubmit={onSubmit}>
    <label htmlFor="source-type">Import from</label>
    <select id="source-type" value={sourceType} disabled={disabled}
      onChange={(event) => onType(event.target.value as ImportSourceType)}>
      <option value="local">Local folder</option>
      <option value="public_git">Public GitHub repository</option>
    </select>
    <label htmlFor="path">{remote ? "Public GitHub HTTPS URL" : "Folder in the allowed workspace"}</label>
    <input id="path" type={remote ? "url" : "text"} value={source} maxLength={4096}
      disabled={disabled} required onChange={(event) => onSource(event.target.value)}
      placeholder={remote ? "https://github.com/owner/repo" : "sample_python_repo"} />
    {remote && <p>Imports the current default branch from a public GitHub repository.</p>}
    <button disabled={disabled || !source.trim()}>{remote ? "Import repository" : "Index folder"}</button>
  </form>;
}
