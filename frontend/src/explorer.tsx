import { useState, useEffect } from "react";
import type { Repository, SearchResponse, SearchResult, SourceRef, Scope } from "./api.js";
import { api, type Neighbors } from "./api.js";
import { useVotes } from "./feedback.js";
import { Compare, Models } from "./compare.js";
import { ResultCard } from "./results.js";
import { RepositoryMap } from "./repository-map.js";
import { AnalysisPanel } from "./analysis.js";
import { Experiments } from "./experiments.js";
import { ConfidenceSummary, RankDetails, ReviewPrompt } from "./insights.js";

export type OpenLinked = (owner: Scope, result: SourceRef) => void;

export function Explorer({
  data,
  repository,
  open,
  linked,
}: {
  data: SearchResponse;
  repository?: Repository;
  open: (result: SearchResult) => void;
  linked: OpenLinked;
}) {
  const feedback = useVotes(data);
  const [dismissed, dismiss] = useState<string[]>([]);
  const [selected, select] = useState<SourceRef | undefined>(data.results[0]);
  const tabs = ["Map", "Similar", "Graph", "Clones", "Anomalies", "Compare", "Models", "Experiments"] as const;
  const [tab, setTab] = useState<(typeof tabs)[number]>("Map");
  const choose: OpenLinked = (owner, hit) => {
    select(hit);
    linked(owner, hit);
  };
  return (
    <div className="explorer">
      <div className="hit-list">
        {data.confidence && <ConfidenceSummary report={data.confidence}/>}
        {feedback.error && <p role="alert">{feedback.error}</p>}
        {feedback.results.map((result, index) => (
          <div key={result.chunk_id} className={selected?.symbol_id === result.symbol_id ? "picked" : ""}>
            {feedback.suggestion?.symbol_id===result.symbol_id && !dismissed.includes(result.symbol_id) &&
              <ReviewPrompt suggestion={feedback.suggestion} onSkip={()=>dismiss(ids=>[...ids,result.symbol_id])}/>}
            {data.session && (
              <div className="voting" role="group" aria-label={"Feedback for " + result.symbol_name}>
                {[1, -1, 0].map((v) => (
                  <button
                    key={v}
                    className="secondary"
                    disabled={feedback.pending || (!v && !feedback.votes[result.symbol_id])}
                    aria-pressed={feedback.votes[result.symbol_id] === v}
                    onClick={() => feedback.vote(result.symbol_id, v)}
                  >
                    {v === 1 ? "Useful" : v === -1 ? "Not useful" : "Undo"}
                  </button>
                ))}
              </div>
            )}
            <ResultCard
              rank={index + 1}
              original={data.ranking?.original_ranks[result.chunk_id] ?? data.results.indexOf(result) + 1}
              result={result}
              repository={repository}
              onOpen={(r) => {
                select(r);
                open(r);
              }}
            >
              {data.rationales?.[result.chunk_id] && <RankDetails info={data.rationales[result.chunk_id]}
                estimate={data.confidence?.estimates[result.symbol_id]} simulated={data.confidence?.simulated}
                initial={data.results.indexOf(result)+1} current={index+1} vote={feedback.votes[result.symbol_id]}/>}
            </ResultCard>
          </div>
        ))}
      </div>
      <aside className="insights">
        <nav aria-label="Search insights">
          {tabs.map((name) => (
            <button key={name} type="button" aria-pressed={tab === name} onClick={() => setTab(name)}>
              {name}
            </button>
          ))}
        </nav>
        {(tab === "Graph" || tab === "Clones" || tab === "Anomalies") &&
          <AnalysisPanel key={tab + (tab === "Anomalies" ? "" : selected?.symbol_id)}
            view={tab} owner={data} selected={selected} choose={tab === "Clones" ? linked : choose} />}
        {tab === "Compare" && <Compare data={data} choose={choose} />}
        {tab === "Experiments" && <Experiments data={data} selected={selected} open={linked} />}
        {tab === "Models" && <Models data={data} />}
        {tab === "Similar" && (
          <Similar key={selected?.symbol_id} selected={selected} data={data} choose={choose} />
        )}
        {tab === "Map" && <RepositoryMap data={data} selected={selected} choose={choose} />}
      </aside>
    </div>
  );
}

function Similar({
  data,
  selected,
  choose,
}: {
  data: SearchResponse;
  selected?: SourceRef;
  choose: OpenLinked;
}) {
  const [neighbors, setNeighbors] = useState<Neighbors>();
  const [error, setError] = useState("");
  useEffect(() => {
    let alive = true;
    if (selected)
      api
        .similar(data, selected.symbol_id)
        .then((v) => {
          if (alive) setNeighbors(v);
        })
        .catch((e) => {
          if (alive) setError(String(e));
        });
    return () => {
      alive = false;
    };
  }, [data, selected]);
  if (!selected) return <p>Select a symbol on the map to start.</p>;
  if (error) return <p role="alert">{error}</p>;
  if (!neighbors) return <p role="status">Finding similar symbols…</p>;
  return (
    <>
      <header>
        Similar to <strong>{selected.symbol_name}</strong>
      </header>
      <p className="caption">Cosine similarity · Choose a neighbor to inspect its closest fragment.</p>
      {!neighbors.results.length && <p>No comparable symbols found.</p>}
      <div className="symbol-list" style={{ maxHeight: "none" }}>
        {neighbors.results.map((r) => (
          <button key={r.chunk_id} onClick={() => choose(neighbors, r)}>
            {r.score.toFixed(3)} · {r.symbol_name}
            <small>
              {r.file_path} · L{r.start_line}–{r.end_line}
            </small>
          </button>
        ))}
      </div>
    </>
  );
}
