import assert from "node:assert/strict";
import {test} from "node:test";
import {renderToStaticMarkup} from "react-dom/server";
import type {Confidence, Report} from "../src/api.js";
import {exportReport,ReportView} from "../src/evaluation.js";
import {ConfidenceSummary, RankDetails, ReviewPrompt} from "../src/insights.js";

test("evaluation separates draft comparisons, intent matrix and live runtime",()=>{
  const row={queries:10,recall_at_5:.5,mrr_at_10:.4,ndcg_at_10:.6,latency_p50_ms:2,latency_p95_ms:8};
  const rows={lexical:row,dense:{...row,ndcg_at_10:.7},hybrid:row};
  const report:Report={status:"PROVISIONAL_DRAFT_LABELS",run:"test",encoder:"test",
    retrieval:{all:rows,dev:rows,test:rows},
    intent:{labels:["semantic","uncertain"],matrix:[[9,1]],metrics:[{precision:1,recall:.9,f1:.947}],
      accuracy:.9,count:10,coverage:.9,macro_f1:.947},
    runtime:{cpu_seconds:7,rss_mib:null,cuda:null}};
  const html=renderToStaticMarkup(<ReportView report={report}/>);
  const votes={ndcg:.8,ms:10,agreement:.5,per_query:[.56]};
  const run={id:1,state:"ready",created:"today",groups:30,parent:null,query:"private",source:"never include",
    metrics:{current:votes,candidate:votes,eligible:true,train:24,validation:6}};
  const exported=exportReport(report,{groups:30,active:null,votes:60,runs:[run]},true);
  assert.equal(JSON.parse(exported).history.runs[0].candidate_ndcg,.8);
  assert.doesNotMatch(exported,/per_query|private|never include/);
  for (const text of ["Provisional","Compare with","+0.1000","P95 ms","Expected rows","90.0%","RAM unavailable","CUDA unavailable"])
    assert.ok(html.includes(text),text);
});

test("confidence withholds unsupported percentages and labels simulation",()=>{
  const report:Confidence={state:"collecting",groups:2,train:0,validation:0,estimates:{},simulated:true};
  const html=renderToStaticMarkup(<ConfidenceSummary report={report}/>);
  assert.match(html,/Demo/);
  assert.match(html,/30 minimum/);
  assert.doesNotMatch(html,/%/);
  const withheld=renderToStaticMarkup(<ConfidenceSummary report={{...report,state:"inconclusive",brier:.35,baseline:.25}}/>);
  assert.match(withheld,/Estimates are withheld/);
  assert.match(withheld,/Brier score 0.350/);
});

test("review prompt is optional and explains disagreement",()=>{
  const html=renderToStaticMarkup(<ReviewPrompt suggestion={{symbol_id:"s",reason:"disagreement"}} onSkip={()=>{}}/>);
  assert.match(html,/BM25 and Dense disagree/);
  assert.match(html,/Dismiss/);
});

test("rank details distinguish model contributions from live votes",()=>{
  const html=renderToStaticMarkup(<RankDetails initial={3} current={1} vote={1} estimate={.72} simulated
    info={{method:"adaptive",total:.25,original_rank:4,contributions:[
      {name:"symbol",value:.35},{name:"<tag>",value:-.1}]}}/>);
  for(const text of ["Demo useful vote estimate 72%","Previous stage #4","Initial rank #3",
    "Current rank #1","-0.10000","+0.35000","&lt;tag&gt;"]) assert.ok(html.includes(text),text);
});
