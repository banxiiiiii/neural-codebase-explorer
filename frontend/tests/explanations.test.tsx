import assert from "node:assert/strict";
import { test } from "node:test";
import { renderToStaticMarkup } from "react-dom/server";
import { AnswerView } from "../src/explanations.js";
import { api } from "../src/api.js";

test("model answers and citation paths are escaped and show exact inclusive ranges", () => {
  const html = renderToStaticMarkup(<AnswerView onOpen={() => {}} response={{
    repo_id: "repo", index_version: "snapshot", status: "answered",
    answer: '<script>alert("bad")</script> [1]',
    citations: [{ chunk_id: "chunk", file_path: "<img>.py", symbol_name: "fixture",
      commit_sha: "snapshot:test", start_line: 12, end_line: 13 }],
  }} />);
  assert.match(html, /&lt;script&gt;/);
  assert.doesNotMatch(html, /<script>|<img>/);
  assert.match(html, /\[1\] &lt;img&gt;\.py · L12–13/);
  assert.match(html, /<button type="button"/);
});

test("abstention displays without fabricated citation buttons", () => {
  const html = renderToStaticMarkup(<AnswerView onOpen={() => {}} response={{
    repo_id: "repo", index_version: "snapshot", status: "insufficient_evidence",
    answer: "There is not enough indexed evidence.", citations: [],
  }} />);
  assert.match(html, /not enough indexed evidence/);
  assert.doesNotMatch(html, /<button/);
});

test("capability and version-pinned explanation requests preserve source error handling", async (t) => {
  const request = { repo_id: "repo/a", question: "normalize inputs", mode: "hybrid" as const,
    index_version: "version #1" };
  const fetch = t.mock.method(globalThis, "fetch", async (input: RequestInfo | URL, options?: RequestInit) => {
    const url = new URL(String(input), "http://localhost");
    if (url.pathname === "/api/explanations") {
      return Response.json({ enabled: false, source_destination: "none", message: "Search works without an API key." });
    }
    if (url.pathname === "/api/ask") {
      assert.equal(options?.method, "POST");
      assert.deepEqual(JSON.parse(String(options?.body)), request);
      return Response.json({ repo_id: "repo/a", index_version: "version #1", citations: [{ file_path: "a #1.py" }] });
    }
    assert.equal(url.pathname, "/api/repos/repo%2Fa/source");
    assert.equal(url.searchParams.get("index_version"), "version #1");
    assert.equal(url.searchParams.get("path"), "a #1.py");
    return Response.json({ detail: "The index changed. Run your search again." }, { status: 409 });
  });
  assert.equal((await api.explanationStatus()).enabled, false);
  const response = await api.ask(request);
  await assert.rejects(api.source(response.repo_id, response.citations[0].file_path, response.index_version), /index changed/);
  assert.equal(fetch.mock.callCount(), 3);
});
