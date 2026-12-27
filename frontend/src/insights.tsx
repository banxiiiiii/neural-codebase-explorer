import type { Confidence, Rationale, Suggestion } from "./api.js";

export function ConfidenceSummary({report}: {report:Confidence}) {
  return <details className="query-intent">
    <summary>{report.simulated && "Demo · "}Vote confidence · {report.state === "collecting" ?
      report.groups + " eligible questions, 30 minimum" : report.state}</summary>
    {report.state === "unavailable" ? <p>Local vote history could not be evaluated.</p> :
      <p>Estimates how often a judged result at this original rank would receive a useful vote.
        Only questions with both vote types qualify. These estimates are provisional and reflect
        selected feedback{report.simulated ? " including simulated votes" : ""}.
        {report.state === "collecting" && " The model needs 24 training questions and 6 validation questions from this snapshot, excluding this question."}
        {report.state === "inconclusive" && " Validation did not beat the average vote rate. Estimates are withheld."}
      </p>}
    {report.brier !== undefined && <p>{report.train} training · {report.validation} validation · Brier score {report.brier.toFixed(3)}
      {" "}vs baseline {report.baseline?.toFixed(3)}. Lower is better.</p>}
  </details>;
}

const reasons = {
  uncertainty: "The estimated vote is closest to a tie.",
  disagreement: "BM25 and Dense disagree most on this result.",
  margin: "Two hybrid scores are close.",
};

export function ReviewPrompt({ suggestion, onSkip }: {suggestion:Suggestion; onSkip:()=>void}) {
  return <div className="review-prompt">
    <span><strong>Suggested review</strong> · {reasons[suggestion.reason]} Vote only if you can judge it.</span>
    <button className="secondary" onClick={onSkip}>Dismiss</button>
  </div>;
}

const descriptions = {
  dense: "Cosine similarity between the query and this indexed fragment. Higher ranks first.",
  lexical: "Matched terms in the indexed text, including symbol and file context. Each term adds to BM25.",
  hybrid: "Each contributing list adds reciprocal rank credit before symbols are grouped.",
  neural: "The neural model reordered the hybrid pool. Its score has no term breakdown.",
  adaptive: "The activated ranker adds these signed feature contributions. The retrieval score is shown separately.",
};

export function RankDetails({info, estimate, simulated, initial, current, vote}: {
  info:Rationale; estimate?:number; simulated?:boolean; initial:number; current:number; vote?:number;
}) {
  const maximum = Math.max(...info.contributions.map(c=>Math.abs(c.value)), 1e-12);
  return <details className="rank-details">
    <summary>Why this result?{estimate !== undefined &&
      <span> · {simulated ? "Demo" : "Provisional"} useful vote estimate {Math.round(estimate*100)}%</span>}</summary>
    <p>{descriptions[info.method]}</p>
    <p>{info.original_rank && <>Previous stage #{info.original_rank} → </>}Initial rank #{initial} · {info.method} score {info.total.toFixed(5)}</p>
    {info.contributions.map((part,i)=><div className="factor" key={i}>
      <span>{part.name}</span>
      <span aria-hidden="true"><i className={part.value<0?"negative":""} style={{width:Math.abs(part.value)/maximum*100+"%"}}/></span>
      <b>{part.value>0?"+":""}{part.value.toFixed(5)}</b>
    </div>)}
    {(initial!==current || vote) && <p>Current rank #{current} after local feedback.
      {vote ? (vote>0?" Marked useful.":" Marked unhelpful.") : ""} Values above describe the original search.</p>}
  </details>;
}
