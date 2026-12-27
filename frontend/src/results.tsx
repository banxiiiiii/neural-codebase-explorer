import { useEffect, useRef } from "react";
import type { Repository, SearchResult } from "./api.js";
import { githubSourceUrl } from "./source-links.js";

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
    <pre ref={container} className="code" tabIndex={0} aria-label={highlight
      ? `Source code, highlighted lines ${highlight.start_line} through ${highlight.end_line}` : "Source code"}><code>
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

export function ResultCard({ result, onOpen, repository, rank, original, children }: {
  children?: React.ReactNode;
  rank?: number; original?: number;
  result: SearchResult;
  onOpen?: (result: SearchResult) => void;
  repository?: Repository;
}) {
  const sourceUrl = githubSourceUrl(repository, result);
  return (
    <article className="result">
      <header className="result-header">
        <div>
          <h3>{rank && <span className="rank">{original && original !== rank ? "#"+original+" → " : ""}#{rank} </span>}{result.symbol_name}</h3>
          <p>{result.file_path} · L{result.start_line}–{result.end_line}</p>
          {rank && <small className="caption">Retrieval score · {result.score.toFixed(4)}</small>}
          {sourceUrl && <a href={sourceUrl} target="_blank" rel="noopener noreferrer">View at commit on GitHub</a>}
        </div>
        {onOpen && (
          <button type="button" className="secondary" onClick={() => onOpen(result)}>
            Open source
          </button>
        )}
      </header>
      {children}
      <CodeLines code={result.code} firstLine={result.start_line} />
    </article>
  );
}
