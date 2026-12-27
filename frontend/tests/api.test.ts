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

test("native selection only requests a path and preserves cancellation and API errors", async t => {
  const types: string[] = [];
  t.mock.method(globalThis, "fetch", async (url: RequestInfo | URL, options?: RequestInit) => {
    assert.equal(url, "/api/imports/pick");
    assert.equal(options?.method, "POST");
    assert.equal(new Headers(options.headers).get("X-NCE-Picker"), "1");
    types.push(JSON.parse(String(options.body)).source_type);
    if (types.length === 3) return Response.json({ detail: "Enter a path." }, { status: 503 });
    return Response.json({ source: types.length === 1 ? null : "src/café #1.py" });
  });
  assert.equal((await api.pick("local")).source, null);
  assert.equal((await api.pick("local_file")).source, "src/café #1.py");
  await assert.rejects(api.pick("local"), /Enter a path/);
  assert.deepEqual(types, ["local", "local_file", "local"]);
});

test("storage rejection gives an actionable import error", async (t) => {
  t.mock.method(globalThis, "fetch", async () => Response.json({
    detail: "Storage could not accept this indexing job.",
  }, { status: 503 }));
  await assert.rejects(api.import("repo"), /Storage could not accept/);
});

test("a saved index with a changed encoder requests reindexing", async (t) => {
  t.mock.method(globalThis, "fetch", async () => Response.json({
    detail: "Embedding configuration changed. Reindex this repository.",
  }, { status: 409 }));
  await assert.rejects(api.search({ repo_id: "saved-repo", query: "forecast" }), /Reindex/);
});

test("snapshot diagnostics pin the requested version and job diagnostics encode identifiers", async (t) => {
  const fetch = t.mock.method(globalThis, "fetch", async (input: RequestInfo | URL) => {
    const url = new URL(String(input), "http://localhost");
    if (url.pathname.startsWith("/api/repos/")) {
      assert.equal(url.pathname, "/api/repos/repo%2Fa/diagnostics");
      assert.equal(url.searchParams.get("index_version"), "v1 #&");
      return Response.json({ detail: "The index changed. Run your search again." }, { status: 409 });
    }
    assert.equal(url.pathname, "/api/jobs/job%2F1/diagnostics");
    return Response.json({ scope: "job", report: null, job_status: "SCANNING" });
  });
  await assert.rejects(api.diagnostics("repo/a", "v1 #&"), /index changed/);
  assert.equal((await api.jobDiagnostics("job/1")).report, null);
  assert.equal(fetch.mock.callCount(), 2);
});

test("import sends local and public Git source types through the existing contract", async (t) => {
  const bodies: unknown[] = [];
  t.mock.method(globalThis, "fetch", async (input: RequestInfo | URL, options?: RequestInit) => {
    assert.equal(String(input), "/api/repos");
    assert.equal(options?.method, "POST");
    bodies.push(JSON.parse(String(options?.body)));
    return Response.json({ repo_id: "repo", job_id: "job" }, { status: 202 });
  });
  await api.import("sample_python_repo");
  await api.import("src/utils.py", "local_file");
  await api.import("https://github.com/team/fixture", "public_git");
  assert.deepEqual(bodies, [
    { source_type: "local", source: "sample_python_repo" },
    { source_type: "local_file", source: "src/utils.py" },
    { source_type: "public_git", source: "https://github.com/team/fixture" },
  ]);
});

test("lexical search sends BM25 mode and preserves versioned results and scores", async (t) => {
  t.mock.method(globalThis, "fetch", async (input: RequestInfo | URL, options?: RequestInit) => {
    assert.equal(String(input), "/api/search");
    assert.deepEqual(JSON.parse(String(options?.body)), {
      repo_id: "saved", query: "HTTPServer2", mode: "lexical", top_k: 5,
    });
    return Response.json({ repo_id: "saved", index_version: "v1", query: "HTTPServer2",
      latency_ms: 1, results: [{ chunk_id: "winning-fragment", start_line: 82, end_line: 90, score: 2.4 }] });
  });
  const response = await api.search({ repo_id: "saved", query: "HTTPServer2", mode: "lexical", top_k: 5 });
  assert.equal(response.index_version, "v1");
  assert.equal(response.results[0].score, 2.4);
  assert.equal(response.results[0].start_line, 82);
});

test("hybrid search submits the requested mode and preserves RRF score and source version", async (t) => {
  t.mock.method(globalThis, "fetch", async (_input: RequestInfo | URL, options?: RequestInit) => {
    assert.deepEqual(JSON.parse(String(options?.body)), {
      repo_id: "saved", query: "normalize inputs", mode: "hybrid", top_k: 3,
    });
    return Response.json({ repo_id: "saved", index_version: "same-snapshot", query: "normalize inputs",
      latency_ms: 2, results: [{ chunk_id: "fused", start_line: 82, end_line: 90, score: 2 / 61 }] });
  });
  const response = await api.search({ repo_id: "saved", query: "normalize inputs", mode: "hybrid", top_k: 3 });
  assert.equal(response.index_version, "same-snapshot");
  assert.equal(response.results[0].score, 2 / 61);
  assert.equal(response.results[0].start_line, 82);
});

test("feedback persists only identifiers and an explicit label",async t=>{
  const spy=t.mock.method(globalThis,"fetch",async (_input: RequestInfo|URL, options?:RequestInit)=>{
    assert.deepEqual(JSON.parse(String(options?.body)),{repo_id:"r",index_version:"v",session:"s",symbol_id:"i",label:1});
    return Response.json({votes:{i:1},order:["i"]});
  });
  await api.vote({repo_id:"r",index_version:"v",session:"s",query:"private",latency_ms:0,results:[]},"i",1);
  assert.equal(spy.mock.callCount(),1);
});
