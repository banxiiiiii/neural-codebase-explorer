import assert from "node:assert/strict";
import { test } from "node:test";
import { renderToStaticMarkup } from "react-dom/server";
import { CodeLines, ResultCard } from "../src/results.js";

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
});
