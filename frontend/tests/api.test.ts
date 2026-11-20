import assert from "node:assert/strict";
import { test } from "node:test";
import { api } from "../src/api.js";

test("search submits the selected repository and opens the result version", async (t) => {
  const candidate = { file_path: "model/forecast #1.py", start_line: 2 };
  const fetch = t.mock.method(globalThis, "fetch", async (
    input: RequestInfo | URL,
    options?: RequestInit,
  ) => {
    const url = new URL(String(input), "http://localhost");
    if (url.pathname === "/api/search") {
      assert.equal(options?.method, "POST");
      assert.deepEqual(JSON.parse(String(options?.body)), {
        repo_id: "repo/a", query: "predict", mode: "dense",
      });
      return Response.json({
        repo_id: "repo/a", index_version: "snapshot-a", results: [candidate],
      });
    }
    assert.equal(url.pathname, "/api/repos/repo%2Fa/source");
    assert.equal(url.searchParams.get("path"), candidate.file_path);
    assert.equal(url.searchParams.get("index_version"), "snapshot-a");
    return Response.json({ detail: "The index changed. Run your search again." }, { status: 409 });
  });
  const search = await api.search({ repo_id: "repo/a", query: "predict", mode: "dense" });
  await assert.rejects(
    api.source(search.repo_id, search.results[0].file_path, search.index_version),
    /index changed/,
  );
  assert.equal(fetch.mock.callCount(), 2);
});
