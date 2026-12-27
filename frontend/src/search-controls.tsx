import type { FormEvent } from "react";
import type { AvailableSearchMode, IntentPrediction, QueryIntent } from "./api.js";

const INTENTS: Record<QueryIntent, string> = {
  exact_symbol: "Exact symbol lookup",
  semantic: "Semantic search",
  test_discovery: "Test discovery",
  class_discovery: "Class discovery",
  similarity: "Similarity search",
};

export function QueryIntentSummary({ intent, automatic }: { intent: IntentPrediction; automatic?: boolean }) {
  return <details className="query-intent">
    <summary>Predicted intent · <strong>{intent.label === "uncertain" ? "Uncertain" : INTENTS[intent.label]}</strong></summary>
    <p>{intent.label === "uncertain"
      ? "The classifier could not identify a clear intent. Try adding a few words about what you want to find."
      : <>Local model score {intent.score.toFixed(2)} out of 1. This score describes how strongly the query matches the label.</>}
      {" "}{automatic ? "Auto can use this label to choose a search mode." : "The prediction leaves your search mode and ranking unchanged."}</p>
  </details>;
}

const LABELS: Record<AvailableSearchMode, string> = {
  dense: "Dense", lexical: "BM25 lexical", hybrid: "Hybrid",
  auto: "Auto",
};
const DESCRIPTIONS: Record<AvailableSearchMode, string> = {
  auto: "Chooses BM25, Dense or Hybrid using query intent and indexed terms. Experimental.",
  dense: "Ranks by cosine similarity. Scores are relative to this mode and query.",
  lexical: "Matches words and identifiers with BM25. Scores are relative to this mode and query.",
  hybrid: "Combines dense and BM25 rankings. Scores are relative ranking values, not probabilities.",
};
export const modeLabel = (mode: AvailableSearchMode) => LABELS[mode];

export function SearchControls({ query, mode, disabled, onQuery, onMode, onSubmit }: {
  query: string;
  mode: AvailableSearchMode;
  disabled: boolean;
  onQuery: (query: string) => void;
  onMode: (mode: AvailableSearchMode) => void;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
}) {
  return <><form className="search-form" onSubmit={onSubmit}>
    <div>
      <label htmlFor="query">What are you looking for?</label>
      <input type="search" id="query" value={query} maxLength={1000} disabled={disabled}
        onChange={(event) => onQuery(event.target.value)} />
    </div>
    <div className="search-mode">
      <label htmlFor="search-mode">Search mode</label>
      <select id="search-mode" value={mode} disabled={disabled}
        onChange={(event) => onMode(event.target.value as AvailableSearchMode)}>
        <option value="dense">Dense</option>
        <option value="lexical">BM25 lexical</option>
        <option value="hybrid">Hybrid</option>
        <option value="auto">Auto</option>
      </select>
    </div>
    <button disabled={disabled || !query.trim()}>Search</button>
  </form><p>{DESCRIPTIONS[mode]}</p></>;
}
