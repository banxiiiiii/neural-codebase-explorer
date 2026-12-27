import { useEffect, useState } from "react";
import { api, type SearchResponse, type Profiles, type Votes } from "./api.js";

export function useVotes(data: SearchResponse) {
  const [state, setState] = useState<Votes>();
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const byId = new Map(data.results.map((r) => [r.symbol_id, r]));
  async function vote(id: string, label: number) {
    setPending(true);
    setError("");
    try {
      setState(await api.vote(data, id, label));
    } catch (e) {
      setError(String(e));
    } finally {
      setPending(false);
    }
  }
  return {
    vote,
    error,
    pending,
    votes: state?.votes ?? {},
    suggestion: state ? state.suggestion : data.suggestion,
    results: state ? state.order.map((id) => byId.get(id)!).filter(Boolean) : data.results,
  };
}

export function Training({ data }: { data: SearchResponse }) {
  const [profiles, setProfiles] = useState<Profiles>();
  const [error, setError] = useState("");
  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    let active = true,
      timer: ReturnType<typeof setTimeout>;
    async function load() {
      try {
        const p = await api.profiles(data);
        if (active) {
          setProfiles(p);
          setError("");
          timer = setTimeout(load, 3500);
        }
      } catch (e) {
        if (active) setError(String(e));
      }
    }
    void load();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [data, refresh]);
  async function change(id: number | null, rollback = false) {
    if (!profiles) return;
    try {
      setProfiles(await api.changeProfile(data, profiles.active, id, rollback ? "rollback" : "activate"));
      setError("");
      setRefresh((n) => n + 1);
    } catch (e) {
      setError(String(e));
    }
  }
  return (
    <section className="model">
      <h3>Adaptive ranking</h3>
      {error && <p role="alert">{error}</p>}
      <button className="secondary" onClick={() => setRefresh((n) => n + 1)}>
        Refresh
      </button>
      {profiles && (
        <>
          <p>
            {profiles.votes} votes · {profiles.groups} eligible queries
          </p>
          <progress
            aria-label="Query groups toward training"
            value={profiles.groups}
            max={Math.max(30, (profiles.runs[0]?.groups ?? 0) + 10)}
          />
          <small>
            Mark both a useful and an unhelpful result per query. Training starts at 30 eligible queries
            with enough validation data, then every 10 more.
          </small>
          <p>Active · {profiles.active === null ? "Baseline" : "Model #" + profiles.active}</p>
          {profiles.active !== null && <button onClick={() => change(null, true)}>Restore baseline</button>}
          <small>
            Enable the activated ranker for a new hybrid search. These scores cover judged pairs only.
          </small>
          {profiles.runs.map((run) => (
            <article className="model" key={run.id}>
              <strong>
                #{run.id} · {run.state}
              </strong>
              <small>{run.created} UTC</small>
              {run.metrics && (
                <>
                  <p>
                    {run.metrics.train} training · {run.metrics.validation} validation
                  </p>
                  <small>
                    {run.parent === null ? "Baseline" : "Model #" + run.parent} → Candidate #{run.id}
                  </small>
                  {run.state === "inconclusive" && (
                    <p className="caption">
                      No clear gain on the validation groups. Current ranking retained.
                    </p>
                  )}
                  <dl>
                    {(["ndcg", "agreement", "ms"] as const).map((k) => (
                      <div key={k}>
                        <dt>{k === "ndcg" ? "nDCG@10" : k === "ms" ? "Evaluation ms" : k}</dt>
                        <dd>
                          {run.metrics!.current[k].toFixed(3)} → {run.metrics!.candidate[k].toFixed(3)}
                        </dd>
                      </div>
                    ))}
                  </dl>
                  <div className="validation-chart" aria-hidden="true">
                    {run.metrics.current.per_query.map((score, i) => (
                      <div key={i}>
                        <i style={{ height: score * 100 + "%" }} />
                        <i style={{ height: run.metrics!.candidate.per_query[i] * 100 + "%" }} />
                      </div>
                    ))}
                  </div>
                  <small>nDCG@10 by query · Gray previous · Green candidate</small>
                  <details>
                    <summary>Validation queries</summary>
                    {run.metrics.current.per_query.map((score, i) => (
                      <small key={i}>
                        Q{i + 1} · {score.toFixed(3)} → {run.metrics!.candidate.per_query[i].toFixed(3)}
                      </small>
                    ))}
                  </details>
                  {run.state === "ready" && profiles.active === run.parent && (
                    <button onClick={() => change(run.id)}>Activate #{run.id}</button>
                  )}
                  {run.id === profiles.active && (
                    <button onClick={() => change(run.parent, true)}>Roll back</button>
                  )}
                </>
              )}
            </article>
          ))}
        </>
      )}
    </section>
  );
}

export function DemoReplay({ data }: { data: SearchResponse }) {
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState("");
  async function run() {
    setPending(true);
    setMessage("Replaying simulated feedback…");
    try {
      const r = await api.replay(data);
      setMessage(
        "Simulated votes recorded for " +
          r.submitted +
          " of " +
          r.total +
          " questions. Check training below.",
      );
    } catch (e) {
      setMessage(String(e));
    } finally {
      setPending(false);
    }
  }
  return (
    <section className="model">
      <h3>Demonstration only</h3>
      <p>Use the sample votes to train a local candidate. Scores reflect simulated preferences.</p>
      <button disabled={pending} onClick={run}>
        Replay simulated feedback
      </button>
      <small role="status">{message}</small>
    </section>
  );
}
