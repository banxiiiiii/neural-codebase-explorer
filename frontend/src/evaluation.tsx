import { useEffect, useState } from "react";
import { api } from "./api.js";
import type { Profiles, Report, RetrievalMetrics, Scope, SearchMode } from "./api.js";
import { modeLabel } from "./search-controls.js";

const modes: SearchMode[] = ["lexical","dense","hybrid"];
const metrics = [
  ["recall_at_5","Recall@5"],["mrr_at_10","MRR@10"],["ndcg_at_10","nDCG@10"],
  ["latency_p50_ms","Median ms"],["latency_p95_ms","P95 ms"],
] as const;
type Metric = Exclude<keyof RetrievalMetrics,"queries">;
const percent = (x:number) => (100*x).toFixed(1)+"%";

export function exportReport(report:Report, history:Profiles|undefined, demo:boolean) {
  const runs=history?.runs.map(({id,state,groups,parent,created,metrics})=>({
    id,state,groups,parent,created,training:metrics?.train,validation:metrics?.validation,
    prior_ndcg:metrics?.current.ndcg, candidate_ndcg:metrics?.candidate.ndcg,
    candidate_agreement:metrics?.candidate.agreement
  }));
  return JSON.stringify({report,demo,history:history?{
    active:history.active,votes:history.votes,groups:history.groups,runs
  }:null},null,2);
}

export function EvaluationDashboard({scope, demo}: {scope?:Scope; demo:boolean}) {
  const [open,setOpen] = useState(false);
  const [refresh, reload] = useState(0);
  const [report,setReport] = useState<Report>();
  const [history,setHistory] = useState<Profiles>();
  const [error,setError] = useState("");
  const [historyError,setHistoryError] = useState("");
  const repo = scope?.repo_id, version = scope?.index_version;
  useEffect(()=>{
    if (!open) return;
    let live=true;
    setError(""); setHistoryError(""); setHistory(undefined); setReport(undefined);
    api.evaluation().then(r=>{if(live) setReport(r);}).catch(e=>{if(live) setError(String(e));});
    if (repo && version) api.profiles({repo_id:repo,index_version:version})
      .then(h=>{if(live) setHistory(h);}).catch(e=>{if(live) setHistoryError(String(e));});
    return ()=>{live=false;};
  },[open,refresh,repo,version]);
  return <section className="evaluation">
    <button className="secondary" aria-expanded={open} onClick={()=>setOpen(!open)}>
      {open?"Hide evaluation":"ML evaluation"}</button>
    {open && <div className="panel">
      <div className="eval-head"><h2>Model evaluation</h2>
        <button className="secondary" onClick={()=>reload(n=>n+1)}>Refresh</button>
        {report && <a download="explorer-evaluation.json"
          href={"data:application/json;charset=utf-8,"+encodeURIComponent(exportReport(report,history,demo))}>Export JSON</a>}
      </div>
      {error ? <p role="alert">{error}</p> : report ? <ReportView report={report}/> :
        <p role="status">Loading recorded measurements…</p>}
      <h3>Local training history {demo && "· simulated feedback"}</h3>
      {historyError ? <p role="alert">{historyError}</p> : !version ?
        <p>Choose an indexed repository to see its local runs.</p> : history ?
        <History profiles={history}/> : <p>Loading local runs…</p>}
    </div>}
  </section>;
}

function History({profiles:p}: {profiles:Profiles}) {
  return <>
    <p>{p.votes} votes · {p.groups} eligible queries · {p.active===null?"Baseline active":"Active model #"+p.active}</p>
    {p.runs.length>0 && <div className="eval-scroll"><table>
      <caption>Last 20 runs · compatible repository settings across snapshots · judged pairs only</caption>
      <thead><tr>{["Run","UTC","State","Training","Validation","Previous nDCG","Candidate nDCG","Pair accuracy"].map(t=><th key={t}>{t}</th>)}</tr></thead>
      <tbody>{p.runs.map(r=><tr key={r.id}><th>#{r.id}</th><td>{r.created}</td><td>{r.state}</td>
        <td>{r.metrics?.train??"—"}</td><td>{r.metrics?.validation??"—"}</td>
        <td>{r.metrics?.current.ndcg.toFixed(3)??"—"}</td><td>{r.metrics?.candidate.ndcg.toFixed(3)??"—"}</td>
        <td>{r.metrics?percent(r.metrics.candidate.agreement):"—"}</td></tr>)}</tbody>
    </table></div>}
  </>;
}

export function ReportView({report}: {report:Report}) {
  const [split,setSplit] = useState<keyof Report["retrieval"]>("all");
  const [metric,setMetric] = useState<Metric>("ndcg_at_10");
  const [baseline,setBaseline] = useState<SearchMode>("lexical");
  const rows=report.retrieval[split], intent=report.intent, runtime=report.runtime;
  const latency=metric.startsWith("latency");
  const ceiling=latency?Math.max(.001,...modes.map(mode=>rows[mode][metric])):1;
  return <>
    <p className="eval-notice"><strong>Provisional</strong> · Saved benchmark predictions scored against draft labels.
      Three Python repositories, Jina CPU and BM25. These timings exclude HTTP and cold start.</p>
    <div className="eval-head">
      <h3>Retrieval · {rows.lexical.queries} queries</h3>
      <label>Split <select value={split} onChange={e=>setSplit(e.target.value as typeof split)}>
        <option value="all">All</option><option value="dev">Development</option><option value="test">Test</option>
      </select></label>
      <label>Metric <select value={metric} onChange={e=>setMetric(e.target.value as Metric)}>
        {metrics.map(([id,title])=><option key={id} value={id}>{title}</option>)}</select></label>
      <label>Compare with <select value={baseline} onChange={e=>setBaseline(e.target.value as SearchMode)}>
        {modes.map(mode=><option key={mode} value={mode}>{modeLabel(mode)}</option>)}</select></label>
    </div>
    <p className="caption">{latency?"Lower is better · warm retrieval in milliseconds":"Higher is better · scale from 0 to 1"} · Change from {modeLabel(baseline)}</p>
    {modes.map(mode=>{
      const value=rows[mode][metric], delta=value-rows[baseline][metric];
      return <div key={mode} className="eval-bar"><span>{modeLabel(mode)}</span>
        <span aria-hidden="true"><i style={{width:100*value/ceiling+"%"}}/></span>
        <b>{value.toFixed(latency?2:4)}</b><span>{mode===baseline?"Baseline":(delta>0?"+":"")+delta.toFixed(latency?2:4)}</span>
      </div>;
    })}
    <div className="eval-scroll"><table><thead><tr><th>Method</th>
      {metrics.map(([k,title])=><th key={k}>{title}</th>)}</tr></thead>
      <tbody>{modes.map(mode=><tr key={mode}><th>{modeLabel(mode)}</th>
        {metrics.map(([k])=><td key={k}>{rows[mode][k].toFixed(k.startsWith("latency")?2:4)}</td>)}</tr>)}</tbody>
    </table></div>
    <h3>Intent classifier · {intent.count} authored queries</h3>
    <p>Accuracy {percent(intent.accuracy)} · Macro F1 {intent.macro_f1.toFixed(3)} · Coverage {percent(intent.coverage)}</p>
    <div className="eval-scroll"><table>
      <caption>Expected rows and predicted columns · Uncertain predictions count as misses</caption>
      <thead><tr><th>Expected</th>{intent.labels.map(l=><th key={l}>{l.replaceAll("_"," ")}</th>)}
        <th>Precision</th><th>Recall</th><th>F1</th></tr></thead>
      <tbody>{intent.matrix.map((row,i)=><tr key={i}><th>{intent.labels[i].replaceAll("_"," ")}</th>
        {row.map((v,j)=><td key={j} className={i===j?"correct":v?"miss":""}>{v}</td>)}
        <td>{percent(intent.metrics[i].precision)}</td><td>{percent(intent.metrics[i].recall)}</td>
        <td>{intent.metrics[i].f1.toFixed(3)}</td></tr>)}</tbody>
    </table></div>
    <h3>Current backend process</h3>
    <p>CPU time {runtime.cpu_seconds.toFixed(1)} s · RAM {runtime.rss_mib===null?"unavailable":runtime.rss_mib.toFixed()+" MiB"}
      {" "}· CUDA {runtime.cuda?runtime.cuda.allocated_mib.toFixed()+" MiB allocated":"unavailable"}</p>
  </>;
}
