import { useState } from "react";
import { api } from "./api.js";
import type { AdapterTrial, ChangeType, Expansion, Impact, LearnedGraph, SearchResponse, SourceRef } from "./api.js";
import type { OpenLinked } from "./explorer.js";

const modes = {
  graph: ["GraphSAGE", "Train and explore", "Learn symbol neighborhoods from static links and compare them with the original vectors."],
  impact: ["Change impact", "Trace dependents", "Follow reverse dependencies up to three steps. Scores prioritize review using illustrative examples. They cannot predict breakage reliably."],
  expand: ["Query expansion", "Compare expansion", "Use top matches to suggest identifiers. Compare BM25 before and after adding them at reduced weight."],
  tune: ["Embedding adapter", "Train and compare", "Fit a temporary query adapter from explicit votes. The saved encoder, document vectors and search order stay unchanged."],
} as const;
type Mode = keyof typeof modes;
type Output = LearnedGraph | Impact | Expansion | AdapterTrial;
type Props = { data: SearchResponse; selected?: SourceRef; open: OpenLinked };
const percent = (value:number) => (value*100).toFixed(1)+"%";

export function Experiments(props:Props) {
  const [mode, setMode] = useState<Mode>("graph");
  const needsSymbol = mode==="graph" || mode==="impact";
  return <section className="experiment">
    <label>Experiment
      <select value={mode} onChange={e=>setMode(e.target.value as Mode)}>
        {(Object.keys(modes) as Mode[]).map(m=><option key={m} value={m}>{modes[m][0]}</option>)}
      </select>
    </label>
    <p className="caption">{modes[mode][2]}</p>
    <header>{needsSymbol ? props.selected?.symbol_name : props.data.query}</header>
    {needsSymbol && !props.selected ? <p>Select a result or a map symbol to start.</p> :
      <Run key={mode+(needsSymbol ? props.selected?.symbol_id : "")} {...props} mode={mode}/>}
  </section>;
}

function Run({data,selected,open,mode}:Props & {mode:Mode}) {
  const [pending,setPending]=useState(false);
  const [error,setError]=useState("");
  const [change,setChange]=useState<ChangeType>("signature");
  const [terms,setTerms]=useState(3);
  const [output,setOutput]=useState<Output>();
  async function run() {
    setPending(true); setError(""); setOutput(undefined);
    try {
      const result=await (mode==="graph" ? api.learnedGraph(data,selected!.symbol_id)
        : mode==="impact" ? api.impact(data,selected!.symbol_id,change)
        : mode==="expand" ? api.expand(data,terms) : api.adapter(data));
      if(result.repo_id!==data.repo_id || result.index_version!==data.index_version)
        throw new Error("The index changed. Run your search again.");
      setOutput(result);
    } catch(e) { setError(String(e)); }
    finally { setPending(false); }
  }
  return <>
    {mode==="impact" && <label>Proposed change
      <select value={change} disabled={pending} onChange={e=>{setChange(e.target.value as ChangeType);setOutput(undefined);}}>
        <option value="signature">Signature or interface</option>
        <option value="behavior">Internal behavior</option>
      </select></label>}
    {mode==="expand" && <label>Maximum added terms
      <select value={terms} disabled={pending} onChange={e=>{setTerms(Number(e.target.value));setOutput(undefined);}}>
        {[1,2,3,4,5].map(n=><option key={n}>{n}</option>)}
      </select></label>}
    <button className="run-trial" disabled={pending} onClick={run}>{pending?"Running…":modes[mode][1]}</button>
    {error && <p role="alert">{error}</p>}
    {output && <TrialResults output={output} open={open}/>}
  </>;
}

function PathLabel({hit}:{hit:SourceRef}) {
  return <><strong>{hit.symbol_name}</strong><small>{hit.file_path} · L{hit.start_line}–{hit.end_line}</small></>;
}

export function TrialResults({output,open}:{output:Output;open:OpenLinked}) {
  if ("metrics" in output) {
    const m=output.metrics;
    if (!m.validation) return <p>Found {m.edges} links and {m.pairs} comparable pairs. GraphSAGE needs at least five links with five distinct nonlinks.</p>;
    return <>
      <p>{m.edges} static links · {m.pairs-m.validation} training pairs · {m.validation} validation pairs</p>
      <p className="caption">Held-out link preference · Original {percent(m.baseline!)} · Learned {percent(m.learned!)}. Similarity alone does not establish a dependency.</p>
      {!output.results.length && <p>No resolved links for this symbol. Try another result.</p>}
      <div className="symbol-list analysis-list">{output.results.map(row=>
        <button key={row.source.symbol_id} onClick={()=>open(output,row.source)}>
          <PathLabel hit={row.source}/>
          <small>Cosine {row.baseline.toFixed(3)} → {row.cosine.toFixed(3)}</small>
          <small className="relation">{row.relations.join(" · ") || "No direct static link"}</small>
        </button>)}</div>
    </>;
  }
  if ("count" in output) return <>
    <p>{output.results.length} of {output.count} potential dependents</p>
    {!output.count && <p className="caption">No reverse links resolved. Dynamic dependencies may be missing.</p>}
    {output.results.map(row=><div className="impact-path" key={row.path.at(-1)!.source.symbol_id}>
      <small>Review priority {row.score.toFixed(3)} · {row.path.length} {row.path.length===1?"step":"steps"}</small>
      {row.path.map(step=><button key={step.source.symbol_id} onClick={()=>open(output,step.source)}>
        <span>{step.relation} </span><PathLabel hit={step.source}/>
      </button>)}
    </div>)}
  </>;
  const expansion="terms" in output;
  if (!expansion && output.state==="collecting") return <p>
    {output.simulated && "Demo · "}Found {output.training} training and {output.validation} validation questions.
    Use Hybrid with local feedback and mark a useful and an unhelpful hit for each of at least 10 other questions.
    Training needs 8 training and 2 validation groups in live sessions. {output.simulated && "Try replaying simulated feedback in Models."}
  </p>;
  return <>
    {expansion ? <p>{output.terms.length ? "Added "+output.terms.join(", ") : "No eligible expansion terms."}
      <small>{output.dense_seeds} positive dense matches used alongside BM25. Check for topic drift.</small></p> :
      <p>{output.simulated && "Simulated demo · "}Rank {output.rank} adapter · {output.state}
        <small>{output.training} training · {output.validation} validation questions</small>
        <small>Validation pair agreement {percent(output.before!)} → {percent(output.after!)}. Preview only.</small>
      </p>}
    <div className="trial-columns">{[output.baseline,output.results].map((hits,i)=>
      <div key={i}><header>{expansion ? (i?"Expanded":"BM25") : (i?"Adapted":"Dense")}</header>
        {!hits.length && <small>No matches</small>}
        {hits.map((hit,j)=><button key={hit.chunk_id} onClick={()=>open(output,hit)}>
          <span>#{j+1} · {hit.score.toFixed(3)}</span><PathLabel hit={hit}/>
        </button>)}
      </div>)}</div>
  </>;
}
