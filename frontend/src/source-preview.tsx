import { useEffect, useRef } from "react";
import type { SearchResult, SourceFile } from "./api.js";
import { CodeLines } from "./results.js";

export function SourcePreview({ result, file, onClose }: {
  result: Pick<SearchResult, "chunk_id" | "file_path" | "start_line" | "end_line">;
  file?: Pick<SourceFile, "code">; onClose: () => void;
}) {
  const panel = useRef<HTMLElement>(null);
  useEffect(() => {
    if (file) {
      panel.current?.focus({ preventScroll: true });
      panel.current?.scrollIntoView({ block: "nearest" });
    }
  }, [result.chunk_id, result.start_line, result.end_line, file?.code]);
  return <section ref={panel} className="preview" aria-label="Indexed source" tabIndex={-1}
    onKeyDown={(event) => { if (event.key === "Escape") { event.preventDefault(); onClose(); } }}>
    <header className="result-header">
      <div><h2>{result.file_path}</h2><p>Indexed lines {result.start_line}–{result.end_line}. Press Escape to close.</p></div>
      <button type="button" className="secondary" onClick={onClose}>Close source</button>
    </header>
    {file ? <CodeLines code={file.code} highlight={result} /> : <p role="status">Loading source…</p>}
  </section>;
}
