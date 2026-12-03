import assert from "node:assert/strict";
import { test } from "node:test";
import { renderToStaticMarkup } from "react-dom/server";
import type { DiagnosticsResponse } from "../src/api.js";
import { DiagnosticsPanel } from "../src/diagnostics.js";

const base: DiagnosticsResponse = {
  scope: "snapshot", repo_id: "repo", index_version: "v1",
  job_id: null, job_status: null, report: null,
};

test("historical diagnostics are explicitly unavailable, distinct from a clean report", () => {
  const unavailable = renderToStaticMarkup(<DiagnosticsPanel response={base} />);
  assert.match(unavailable, /Indexed source details/);
  assert.match(unavailable, /Diagnostics unavailable.*Reindex/);
  assert.doesNotMatch(unavailable, /No findings/);
  const clean = renderToStaticMarkup(<DiagnosticsPanel response={{ ...base, report: {
    scanner: { records: [], counts: {}, truncated: false, accepted_files: 2, accepted_bytes: 42, complete: true },
    parser: { records: [], counts: {}, truncated: false },
  } }} />);
  assert.match(clean, /2 files accepted/);
  assert.equal(Array.from(clean.matchAll(/No findings/g)).length, 2);
  assert.doesNotMatch(clean, /unavailable|Incomplete scan/);
});

test("failed attempts show incomplete and capped scan totals without source links", () => {
  const html = renderToStaticMarkup(<DiagnosticsPanel response={{ ...base,
    scope: "job", job_id: "failed", job_status: "FAILED", report: {
      scanner: { records: [{ code: "source_limit", file_path: "<unsafe>.py", message: "Entry skipped." }],
        counts: { source_limit: 1, unsupported_language: 102 }, truncated: true,
        accepted_files: 3, accepted_bytes: 100, complete: false },
      parser: null,
    },
  }} />);
  assert.match(html, /Last indexing attempt/);
  assert.match(html, /Attempt status: failed/);
  assert.match(html, /Incomplete scan/);
  assert.match(html, /103 findings/);
  assert.match(html, /Showing 1 findings; totals include records beyond this limit/);
  assert.match(html, /Parser details unavailable/);
  assert.match(html, /&lt;unsafe&gt;\.py/);
  assert.doesNotMatch(html, /href=|<unsafe>/);
});

test("parser findings render inclusive ranges and escape paths and symbol hints", () => {
  const html = renderToStaticMarkup(<DiagnosticsPanel response={{ ...base, report: {
    scanner: null, parser: {
      records: [{ code: "definition_omitted", file_path: "partial.py", start_line: 2, end_line: 4,
        symbol_name: "<script>", message: "An invalid definition was omitted." }],
      counts: { definition_omitted: 1 }, truncated: false,
    },
  } }} />);
  assert.match(html, /Scanner details unavailable/);
  assert.match(html, /partial\.py.*L2–4/);
  assert.match(html, /&lt;script&gt;/);
  assert.doesNotMatch(html, /<script>/);
});
