import assert from "node:assert/strict";
import { test } from "node:test";
import { renderToStaticMarkup } from "react-dom/server";
import { modeLabel, QueryIntentSummary, SearchControls } from "../src/search-controls.js";

test("intent details distinguish a model score from the selected search mode", () => {
  const html = renderToStaticMarkup(<QueryIntentSummary intent={{label: "test_discovery", score: 0.836}} />);
  assert.match(html, /Predicted intent/);
  assert.match(html, /Test discovery/);
  assert.match(html, /0\.84 out of 1/);
  assert.match(html, /search mode and ranking unchanged/);
});

test("uncertain classification has no score", () => {
  const html = renderToStaticMarkup(<QueryIntentSummary intent={{label: "uncertain"}} />);
  assert.match(html, /Uncertain/);
  assert.doesNotMatch(html, /model score/);
});

const callbacks = { onQuery: () => {}, onMode: () => {}, onSubmit: () => {} };

test("automatic routing is explicit and explains its use of intent", () => {
  const html = renderToStaticMarkup(<SearchControls {...callbacks} query="predict"
    mode="auto" disabled={false} />);
  assert.match(html, /value="auto" selected="">Auto/);
  assert.match(html, /Chooses BM25, Dense or Hybrid/);
  const detail = renderToStaticMarkup(<QueryIntentSummary automatic intent={{label:"semantic", score:.8}} />);
  assert.match(detail, /Auto can use this label/);
});

test("search controls offer all three modes and preserve selected BM25 query", () => {
  const html = renderToStaticMarkup(<SearchControls {...callbacks} query="normalize_inputs"
    mode="lexical" disabled={false} />);
  assert.match(html, /Search mode/);
  assert.match(html, /value="lexical" selected="">BM25 lexical/);
  assert.match(html, /value="normalize_inputs"/);
  assert.match(html, /value="hybrid">Hybrid/);
  assert.doesNotMatch(html, /disabled=/i);
  assert.equal(modeLabel("lexical"), "BM25 lexical");
  assert.equal(modeLabel("dense"), "Dense");
  assert.equal(modeLabel("hybrid"), "Hybrid");
});

test("hybrid mode explains rank fusion score semantics and selection", () => {
  const html = renderToStaticMarkup(<SearchControls {...callbacks} query="normalize inputs"
    mode="hybrid" disabled={false} />);
  assert.match(html, /value="hybrid" selected="">Hybrid/);
  assert.match(html, /Combines dense and BM25 rankings/);
  assert.match(html, /not probabilities/);
});

test("busy or missing-repository state disables controls and empty queries disable search", () => {
  const disabled = renderToStaticMarkup(<SearchControls {...callbacks} query="inputs"
    mode="dense" disabled={true} />);
  assert.equal(Array.from(disabled.matchAll(/disabled=""/g)).length, 3);
  const empty = renderToStaticMarkup(<SearchControls {...callbacks} query=" "
    mode="dense" disabled={false} />);
  assert.match(empty, /<button disabled="">Search/);
});
