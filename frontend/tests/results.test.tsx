import assert from "node:assert/strict";
import { test } from "node:test";
import { renderToStaticMarkup } from "react-dom/server";
import { CodeLines, ResultCard } from "../src/results.js";
import { SourcePreview } from "../src/source-preview.js";

test("a result shows its path, source range, and escaped source", () => {
  const html = renderToStaticMarkup(
    <ResultCard
      result={{
        chunk_id: "1", symbol_id: "symbol", symbol_name: "Forecast.predict",
        file_path: "forecast.py", commit_sha: "snapshot:test", start_line: 12, end_line: 13,
        score: 0.8, code: 'def predict():\n    return "<script>"',
      }}
      onOpen={() => {}}
    />,
  );
  assert.match(html, /forecast\.py · L12–13/);
  assert.match(html, /Open source/);
  assert.match(html, /&lt;script&gt;/);
  assert.doesNotMatch(html, /<script>/);
  assert.match(html, /aria-hidden="true">12<\/span>/);
});

test("source preview highlights the inclusive indexed range", () => {
  const html = renderToStaticMarkup(
    <CodeLines code={"first\r\nsecond\r\nthird\r\nfourth\r\n"}
      highlight={{ start_line: 2, end_line: 3 }} />,
  );
  assert.deepEqual(
    Array.from(html.matchAll(/highlighted"><span[^>]+>(\d+)/g), (match) => match[1]),
    ["2", "3"],
  );
  assert.match(html, /tabindex="0"/);
  assert.match(html, /aria-label="Source code, highlighted lines 2 through 3"/);
});

test("source preview offers a labelled keyboard focus target and close instructions", () => {
  const result = { chunk_id: "chunk", symbol_id: "symbol", symbol_name: "fixture", file_path: "fixture.py",
    commit_sha: "snapshot:test", start_line: 2, end_line: 3, code: "source", score: 1 };
  const loading = renderToStaticMarkup(<SourcePreview result={result} onClose={() => {}} />);
  assert.match(loading, /aria-label="Indexed source" tabindex="-1"/);
  assert.match(loading, /Press Escape to close/);
  assert.match(loading, /role="status">Loading source/);
  const ready = renderToStaticMarkup(<SourcePreview result={result} file={{ code: "one\ntwo\nthree\nfour" }} onClose={() => {}} />);
  assert.equal(Array.from(ready.matchAll(/code-line highlighted/g)).length, 2);
});

test("exploration keeps rankings, voting and source controls together", async () => {
  const {Explorer}=await import("../src/explorer.js");
  const result={chunk_id:"hit",symbol_id:"a",symbol_name:"scale",file_path:"x.py",code:"pass",
    score:.032,commit_sha:"fixture",start_line:3,end_line:3};
  const html=renderToStaticMarkup(<Explorer data={{repo_id:"repo",index_version:"v",session:"token",
    results:[result],latency_ms:2,query:"Q"}} open={()=>{}} linked={()=>{}}/>);
  for (const label of ["Map","Similar","Graph","Clones","Anomalies","Compare","Models","Feedback for scale","Useful","Undo","Open source","0.0320"]) {
    assert.ok(html.includes(label),label);
  }
  assert.ok(!html.includes("token"));
});
