import assert from "node:assert/strict";
import { test } from "node:test";
import type { SearchResponse, SourceFile } from "../src/api.js";
import { SearchSession } from "../src/search-session.js";
import { monitorIndexJob, waitForPoll } from "../src/indexing.js";
import type { IndexJob } from "../src/api.js";

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason: Error) => void;
  const promise = new Promise<T>((ok, fail) => { resolve = ok; reject = fail; });
  return { promise, resolve, reject };
}
const result = { chunk_id: "chunk", symbol_id: "symbol", file_path: "fixture.py", symbol_name: "fixture",
  commit_sha: "snapshot:test", start_line: 2, end_line: 3, code: "value\nreturn value", score: 1 };
const response: SearchResponse = { repo_id: "repo", index_version: "v1", query: "fixture", latency_ms: 1, results: [result] };

test("a changed query or repository cannot receive an older search success or error", async () => {
  const first = deferred<SearchResponse>(), second = deferred<SearchResponse>();
  let calls = 0;
  const session = new SearchSession({ search: () => (++calls === 1 ? first.promise : second.promise), source: async () => { throw Error(); } });
  const older = session.search({ repo_id: "repo", query: "old", mode: "dense" });
  session.reset();
  const newer = session.search({ repo_id: "repo", query: "new", mode: "hybrid" });
  second.resolve({ ...response, query: "new" }); await newer;
  first.reject(Error("stale failure")); await older;
  assert.equal(session.getSnapshot().response?.query, "new");
  assert.equal(session.getSnapshot().mode, "hybrid");
  assert.equal(session.getSnapshot().error, "");
  session.reset();
  assert.equal(session.getSnapshot().response, undefined);
});

test("a late success cannot restore results after a reset or a newer failed request", async () => {
  const pending = deferred<SearchResponse>();
  let calls = 0;
  const session = new SearchSession({ search: () => ++calls === 1 ? pending.promise : Promise.reject(Error("current failure")), source: async () => { throw Error(); } });
  const old = session.search({ repo_id: "repo", query: "old" });
  await session.search({ repo_id: "other", query: "new" });
  pending.resolve(response); await old;
  assert.equal(session.getSnapshot().response, undefined);
  assert.equal(session.getSnapshot().error, "current failure");
  assert.equal(session.getSnapshot().searching, false);
});

test("source navigation pins the answer version and ignores closed or replaced previews", async () => {
  const pending = deferred<SourceFile>();
  const opened: string[][] = [];
  const session = new SearchSession({ search: async () => response, source: (...args) => { opened.push(args); return pending.promise; } });
  await session.search({ repo_id: "repo", query: "fixture", mode: "lexical" });
  const open = session.open(result);
  assert.equal(session.getSnapshot().preview?.file, undefined);
  assert.deepEqual(opened, [["repo", "fixture.py", "v1"]]);
  session.closeSource();
  pending.resolve({ file_path: "fixture.py", index_version: "v1", commit_sha: "snapshot:test", code: "source" });
  await open;
  assert.equal(session.getSnapshot().preview, undefined);
  await session.open({ ...result, chunk_id: "foreign" });
  assert.equal(opened.length, 1);
});

test("stale source failure preserves current results and a new search clears that error", async () => {
  const session = new SearchSession({ search: async () => response, source: async () => { throw Error("The index changed. Run your search again."); } });
  await session.search({ repo_id: "repo", query: "fixture" });
  await session.open(result);
  assert.match(session.getSnapshot().error, /index changed/);
  assert.equal(session.getSnapshot().response, response);
  assert.equal(session.getSnapshot().preview, undefined);
  await session.search({ repo_id: "repo", query: "fixture" });
  assert.equal(session.getSnapshot().error, "");
});

test("index monitoring resumes the same job and terminates on either success or failure", async () => {
  for (const terminal of ["COMPLETED", "FAILED"] as const) {
    const statuses: IndexJob["status"][] = ["SCANNING", "EMBEDDING", terminal];
    const observed: string[] = [];
    let polls = 0, waits = 0;
    const final = await monitorIndexJob("job", async (id) => {
      assert.equal(id, "job");
      return { job_id: id, repo_id: "repo", status: statuses[polls++], progress: null, error: terminal === "FAILED" ? "failure" : null };
    }, (job) => observed.push(job.status), new AbortController().signal, async () => { waits++; });
    assert.deepEqual(observed, statuses);
    assert.equal(final.status, terminal);
    assert.equal(waits, 2);
  }
});

test("unmount aborts a pending poll without delivering its eventual state", async () => {
  const pending = deferred<IndexJob>();
  const controller = new AbortController();
  let delivered = 0;
  const task = monitorIndexJob("job", () => pending.promise, () => delivered++, controller.signal);
  controller.abort();
  pending.resolve({ job_id: "job", repo_id: "repo", status: "COMPLETED", progress: 1, error: null });
  await assert.rejects(task, { name: "AbortError" });
  assert.equal(delivered, 0);
  const waitControl = new AbortController();
  const waiting = waitForPoll(10_000, waitControl.signal);
  waitControl.abort();
  await assert.rejects(waiting, { name: "AbortError" });
});

test("polling network failure is reported and can resume without reimporting", async () => {
  const signal = new AbortController().signal;
  await assert.rejects(monitorIndexJob("job", async () => { throw Error("connection lost"); }, () => {}, signal), /connection lost/);
  const final = await monitorIndexJob("job", async () => ({ job_id: "job", repo_id: "repo", status: "COMPLETED", progress: 1, error: null }), () => {}, signal);
  assert.equal(final.job_id, "job");
});

test("map-only source must belong to the active result snapshot", async () => {
  let calls = 0;
  const session = new SearchSession({search:async()=>response,source:async()=>{
    calls++; return {code:"pass",file_path:"other.py",index_version:"v1",commit_sha:"v1"};
  }});
  await session.search({repo_id:"repo",query:"q"});
  const point = {...result,chunk_id:"another",file_path:"other.py"};
  await session.openLinked(response,{...response,index_version:"stale"},point);
  assert.equal(calls,0);
  await session.openLinked(response,response,point);
  assert.equal(session.getSnapshot().preview?.file?.file_path,"other.py");
});

test("comparison uses symbol identity and retains the winning fragment", async () => {
  const {grid}=await import("../src/compare.js");
  const rows=grid({...response,timings:{},unavailable:{},columns:{
    dense:[result],hybrid:[{...result,chunk_id:"other"}]
  }});
  assert.equal(rows.length,1);
  assert.equal(rows[0].cells[0],undefined);
  assert.equal(rows[0].cells[2]?.hit.chunk_id,"other");
});

test("a one-symbol map uses the center and ignores the highlight order", async()=>{
  const {layout}=await import("../src/repository-map.js");
  const point={...result,x:5,y:1,projected:false,cluster:-1};
  const [{x,y}]=layout([point]);
  assert.equal(x,240);assert.equal(y,170);
  assert.deepEqual(layout([]),[]);
});
