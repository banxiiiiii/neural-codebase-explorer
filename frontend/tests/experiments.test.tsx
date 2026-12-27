import assert from "node:assert/strict";
import { test } from "node:test";
import { renderToStaticMarkup } from "react-dom/server";
import { api } from "../src/api.js";
import { Experiments, TrialResults } from "../src/experiments.js";

const scope={repo_id:"r",index_version:"v"};
const a={chunk_id:"c",symbol_id:"s",symbol_name:"prepare",file_path:"data.py",
  start_line:3,end_line:5,code:"private",commit_sha:"abc",score:.66};
const data={...scope,query:"extract",latency_ms:5,results:[a],session:"secret"};
const open=()=>{};

test("trials send only snapshot and experiment inputs",async t=>{
  const calls:unknown[]=[];
  t.mock.method(globalThis,"fetch",async(url:RequestInfo|URL,options?:RequestInit)=>{
    calls.push([url,JSON.parse(String(options?.body))]);
    return Response.json({...scope,results:[]});
  });
  await api.learnedGraph(data,"s");
  await api.impact(data,"s","behavior");
  await api.expand(data,3);
  await api.adapter(data);
  assert.deepEqual(calls,[
    ["/api/graph/learned",{...scope,symbol_id:"s"}],
    ["/api/impact",{...scope,symbol_id:"s",change:"behavior"}],
    ["/api/expand",{...scope,query:"extract",max_terms:3}],
    ["/api/adapter",{...scope,query:"extract"}],
  ]);
});

test("all four experiments are opt-in with current selection",()=>{
  const html=renderToStaticMarkup(<Experiments data={data} selected={a} open={open}/>);
  for(const text of ["GraphSAGE","Change impact","Query expansion","Embedding adapter","prepare","Train and explore"])
    assert.ok(html.includes(text),text);
  assert.doesNotMatch(html,/private|secret/);
});

test("graph comparison reports regressions and keeps inferred neighbors distinct",()=>{
  const html=renderToStaticMarkup(<TrialResults open={open} output={{...scope,
    metrics:{edges:10,pairs:10,validation:2,baseline:1,learned:.5},
    results:[{source:a,cosine:.7,baseline:.4,relations:[]}]}}/>);
  assert.match(html,/Original 100.0% · Learned 50.0%/);
  assert.match(html,/No direct static link/);
  assert.match(html,/L3–5/);
});

test("impact preserves the dependency path and priority",()=>{
  const html=renderToStaticMarkup(<TrialResults open={open} output={{...scope,count:1,
    results:[{path:[{relation:"called by",source:a}],score:.8}]}}/>);
  assert.match(html,/Review priority 0.800/);
  assert.match(html,/called by/);
});

test("query expansion and adapter comparison name their actual baselines",()=>{
  const trial={...scope,baseline:[a],results:[a]};
  const expanded=renderToStaticMarkup(<TrialResults open={open} output={{...trial,terms:["prepare"],dense_seeds:2}}/>);
  assert.match(expanded,/Added prepare/);
  assert.match(expanded,/BM25/);
  const adapter={...trial,training:8,validation:2,simulated:true,rank:8,before:.5,after:.5};
  const tuned=renderToStaticMarkup(<TrialResults open={open} output={{...adapter,state:"inconclusive"}}/>);
  assert.match(tuned,/Simulated demo/);
  assert.match(tuned,/inconclusive/);
  assert.match(tuned,/Preview only/);
  const waiting=renderToStaticMarkup(<TrialResults open={open} output={{...adapter,training:0,validation:0,
    state:"collecting",before:null,after:null}}/>);
  assert.match(waiting,/live sessions/);
  assert.doesNotMatch(waiting,/agreement/);
});
