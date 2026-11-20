import { useEffect, useRef } from "react";
import type { SearchResult } from "./api.js";

export function CodeLines({ code, firstLine = 1, highlight }: {
  code: string;
  firstLine?: number;
  highlight?: Pick<SearchResult, "start_line" | "end_line">;
}) {
  const container = useRef<HTMLPreElement>(null);
  useEffect(() => {
    const view = container.current;
    const firstHit = view?.querySelector<HTMLElement>(".highlighted");
    if (view && firstHit) {
      view.scrollTop = firstHit.offsetTop - view.clientHeight / 3;
    }
  }, [code, highlight]);
  const lines = code.replace(/\r\n/g, "\n").replace(/\n$/, "").split("\n");
  return (
    <pre ref={container} className="code"><code>
      {lines.map((line, index) => {
        const number = firstLine + index;
        const marked = highlight && number >= highlight.start_line && number <= highlight.end_line;
        return (
          <span className={marked ? "code-line highlighted" : "code-line"} key={number}>
            <span className="line-number" aria-hidden="true">{number}</span>
            {line}
          </span>
        );
      })}
    </code></pre>
  );
}

export function ResultCard({ result, onOpen }: {
  result: SearchResult;
  onOpen?: (result: SearchResult) => void;
}) {
  return (
    <article className="result">
      <header className="result-header">
        <div>
          <h3>{result.symbol_name}</h3>
          <p>{result.file_path} · L{result.start_line}–{result.end_line}</p>
        </div>
        {onOpen && (
          <button type="button" className="secondary" onClick={() => onOpen(result)}>
            Open source
          </button>
        )}
      </header>
      <CodeLines code={result.code} firstLine={result.start_line} />
    </article>
  );
}
