import { useEffect, useState } from "react";
import { api } from "./api.js";
import type { Scope, SourceRef, GraphResponse, CloneResponse, AnomalyResponse } from "./api.js";
import type { OpenLinked } from "./explorer.js";

export type AnalysisView = "Graph" | "Clones" | "Anomalies";
type Analysis = GraphResponse | CloneResponse | AnomalyResponse;

export function AnalysisPanel({view, owner, selected, choose}: {
  view: AnalysisView; owner: Scope; selected?: SourceRef; choose: OpenLinked;
}) {
  const [response, setResponse] = useState<Analysis>();
  const [error, setError] = useState("");
  const id = view === "Anomalies" ? undefined : selected?.symbol_id;
  useEffect(() => {
    let current = true;
    const request = view === "Anomalies" ? api.anomalies(owner) :
      id && (view === "Graph" ? api.graph(owner, id) : api.clones(owner, id));
    if (request) request.then(value => {
      if (current) setResponse(value);
    }).catch(err => { if (current) setError(String(err)); });
    return () => { current = false; };
  }, [owner, id, view]);
  if (error) return <p role="alert">{error}</p>;
  if (!id && view !== "Anomalies") return <p>Select a symbol from results or the map.</p>;
  if (!response) return <p role="status">Analyzing indexed source…</p>;
  return <AnalysisResults data={response} selected={selected} choose={choose} />;
}

export function AnalysisResults({data, selected, choose}: {
  data: Analysis; selected?: SourceRef; choose: OpenLinked;
}) {
  const anomalies = "minimum" in data;
  const clones = "eligible" in data;
  if (anomalies && data.count < data.minimum)
    return <p>Found {data.count} complete functions and methods. Anomaly detection needs at least {data.minimum}.</p>;
  if (clones && !data.eligible)
    return <p>Choose a complete function or method with a nontrivial body to compare.</p>;
  return <>
    <header>{anomalies ? <>Outliers among {data.count} functions and methods</> :
      <>{clones ? "Possible clones of" : "Relationships for"} <strong>{selected?.symbol_name}</strong></>}</header>
    <p className="caption">{anomalies ? "Isolation Forest · Unusual metrics can be intentional. Compare each value with the repository median." :
      clones ? "Review candidate pairs before assuming equivalent behavior. Scores are experimental." :
      "Static Python graph · Follow a link to explore another symbol. Dynamic calls can be missing or ambiguous."}</p>
    {!data.results.length && <p>{anomalies ? "No outliers above the threshold." :
      clones ? "No clone candidates above the threshold." : "No resolved links for this symbol."}</p>}
    {clones && selected && <button className="secondary" onClick={() => choose(data,selected)}>Open original</button>}
    <div className={"symbol-list analysis-list" + (!clones && !anomalies ? " graph-branches" : "")}>
      {data.results.map(row => <button key={row.source.symbol_id} onClick={() => choose(data,row.source)}>
        {"relations" in row && <small className="relation">{row.via ?
          <>Two steps via {row.via.symbol_name}</> : row.relations.join(" · ")}</small>}
        <strong>{row.source.symbol_name}</strong> · {row.score.toFixed(3)}
        <small>{row.source.file_path} · L{row.source.start_line}–{row.source.end_line}</small>
        {"syntax" in row && <small>Syntax {row.syntax.toFixed(2)} · Operations {row.operations.toFixed(2)} · Cosine {row.cosine.toFixed(2)}</small>}
        {"differences" in row && row.differences.map(d =>
          <small key={d.metric}>{d.metric} {d.value} · median {d.median}</small>)}
      </button>)}
    </div>
  </>;
}
