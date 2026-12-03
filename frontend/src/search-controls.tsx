import type { FormEvent } from "react";
import type { AvailableSearchMode } from "./api.js";

const LABELS: Record<AvailableSearchMode, string> = {
  dense: "Dense", lexical: "BM25 lexical", hybrid: "Hybrid",
};
const DESCRIPTIONS: Record<AvailableSearchMode, string> = {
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
      </select>
    </div>
    <button disabled={disabled || !query.trim()}>Search</button>
  </form><p>{DESCRIPTIONS[mode]}</p></>;
}
