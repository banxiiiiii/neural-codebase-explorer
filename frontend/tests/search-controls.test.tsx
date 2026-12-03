import assert from "node:assert/strict";
import { test } from "node:test";
import { renderToStaticMarkup } from "react-dom/server";
import { modeLabel, SearchControls } from "../src/search-controls.js";

const callbacks = { onQuery: () => {}, onMode: () => {}, onSubmit: () => {} };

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
