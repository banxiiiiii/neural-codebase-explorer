import assert from "node:assert/strict";
import { test } from "node:test";
import { renderToStaticMarkup } from "react-dom/server";
import { AnalysisResults } from "../src/analysis.js";
import { api } from "../src/api.js";

const scope = {repo_id: "repo", index_version: "v2"};
const source = {symbol_name:"scale", file_path:"data.py", symbol_id:"s1", chunk_id:"c1",
  start_line:3, end_line:6};
const selected = {...source, symbol_name:"estimate", symbol_id:"s2", chunk_id:"c2"};
const common = {selected, choose: () => {}};

test("analysis requests send only the versioned scope and applicable symbol", async t => {
  const calls: string[] = [];
  t.mock.method(globalThis, "fetch", async (url: RequestInfo | URL, options?: RequestInit) => {
    calls.push(String(url));
    assert.deepEqual(JSON.parse(String(options?.body)), url === "/api/anomalies" ?
      scope : {...scope, symbol_id: "s2"});
    return Response.json({...scope, results:[]});
  });
  const owner = {...scope, query:"do not forward", session:"private"};
  await api.graph(owner,"s2");
  await api.clones(owner,"s2");
  await api.anomalies(owner);
  assert.deepEqual(calls, ["/api/graph","/api/clones","/api/anomalies"]);
});

test("graph shows direction, intermediate symbols and indexed lines", () => {
  const html=renderToStaticMarkup(<AnalysisResults {...common} data={{...scope,results:[
    {source,score:.8,relations:["calls"],via:null},
    {source:{...source,symbol_id:"s3",symbol_name:"trim"},score:.4,relations:[],via:source}
  ]}}/>);
  assert.match(html,/calls/);
  assert.match(html,/Two steps via scale/);
  assert.match(html,/data.py · L3–6/);
});

test("clones retain the original for review and display component scores", () => {
  const html=renderToStaticMarkup(<AnalysisResults {...common} data={{...scope,eligible:true,
    results:[{source,score:.8,syntax:.62,operations:.95,cosine:.76}]}}/>);
  assert.match(html,/Possible clones of/);
  assert.match(html,/Open original/);
  assert.match(html,/Syntax 0.62 · Operations 0.95 · Cosine 0.76/);
});

test("anomalies show comparable metrics or explain insufficient data", () => {
  const html=renderToStaticMarkup(<AnalysisResults {...common} data={{...scope,count:30,minimum:8,
    results:[{source,score:.8,differences:[{metric:"branches",value:12,median:1}]}]}}/>);
  assert.match(html,/branches 12 · median 1/);
  const empty=renderToStaticMarkup(<AnalysisResults {...common}
    data={{...scope,count:4,minimum:8,results:[]}}/>);
  assert.match(empty,/needs at least 8/);
});
