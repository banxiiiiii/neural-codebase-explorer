import { useEffect, useState } from "react";
import { api } from "./api.js";
import type { Column, Comparison, ModelStatus, SearchResponse } from "./api.js";
import { DemoReplay, Training } from "./feedback.js";
import type { OpenLinked } from "./explorer.js";

const modes: [Column, string][] = [
  ["lexical", "BM25"],
  ["dense", "Dense"],
  ["hybrid", "Hybrid"],
  ["neural", "Neural"],
];
export function grid(result: Comparison) {
  const ids = new Map<string, string>();
  const ranks = modes.map(
    ([mode]) =>
      new Map(
        result.columns[mode]?.map((hit, i) => {
          ids.set(hit.symbol_id, hit.symbol_name);
          return [hit.symbol_id, { rank: i + 1, hit }] as const;
        }),
      ),
  );
  return Array.from(ids, ([id, name]) => ({ id, name, cells: ranks.map((column) => column.get(id)) }));
}

export function Compare({ data, choose }: { data: SearchResponse; choose: OpenLinked }) {
  const [result, setResult] = useState<Comparison>();
  const [error, setError] = useState("");
  useEffect(() => {
    let alive = true;
    api
      .compare(data)
      .then((r) => {
        if (alive) setResult(r);
      })
      .catch((e) => {
        if (alive) setError(String(e));
      });
    return () => {
      alive = false;
    };
  }, [data]);
  if (error) return <p role="alert">{error}</p>;
  if (!result) return <p role="status">Comparing the same index…</p>;
  return (
    <>
      <header>Top 10 · Select a rank to open its source</header>
      <div className="grid-wrap">
        <table>
          <thead>
            <tr>
              <th>Symbol</th>
              {modes.map(([mode, name]) => (
                <th key={mode}>{name}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {grid(result).map((row) => (
              <tr key={row.id}>
                <th>
                  {row.name}
                  <small>{row.cells.find(Boolean)?.hit.file_path}</small>
                </th>
                {row.cells.map((cell, i) => {
                  const diff = i === 3 && cell && row.cells[2] ? row.cells[2].rank - cell.rank : 0;
                  return (
                    <td key={i}>
                      {cell ? (
                        <button
                          onClick={() => choose(result, cell.hit)}
                          title={cell.hit.file_path + " · " + cell.hit.score}
                        >
                          #{cell.rank} {diff ? (diff > 0 ? "↑" : "↓") + Math.abs(diff) : ""}
                          <small>{cell.hit.score.toFixed(3)}</small>
                        </button>
                      ) : result.unavailable[modes[i][0]] ? (
                        "n/a"
                      ) : (
                        "—"
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="caption">
        — Outside top 10 · Arrows compare neural with hybrid. Scores use different scales.
      </p>
      {Object.entries(result.unavailable).map(([k, v]) => (
        <p className="caption" key={k}>
          {k} · {v}
        </p>
      ))}
      <header>Shared work · milliseconds</header>
      <dl>
        {Object.entries(result.timings).map(([key, ms]) => (
          <div className="stage" key={key}>
            <dt>{key}</dt>
            <dd>
              <meter
                aria-label={key + " time as a share of total"}
                min={0}
                max={Math.max(0.001, result.timings.total)}
                value={ms}
              />
              {ms.toFixed(2)}
            </dd>
          </div>
        ))}
      </dl>
    </>
  );
}

export function Models({ data }: { data: SearchResponse }) {
  const [status, setStatus] = useState<ModelStatus>();
  const [map, setMap] = useState<string>("Checking…");
  const [error, setError] = useState("");
  useEffect(() => {
    let alive = true;
    api
      .map(data)
      .then((m) => {
        if (alive) setMap(m.state === "ready" ? m.points.length + " symbols · " + m.method : m.state);
      })
      .catch(() => {
        if (alive) setMap("Unavailable");
      });
    api
      .models()
      .then((s) => {
        if (alive) setStatus(s);
      })
      .catch((e) => {
        if (alive) setError(String(e));
      });
    return () => {
      alive = false;
    };
  }, [data]);
  if (!status) return <p>{error || "Reading model status…"}</p>;
  return (
    <>
      <header>Active index · {data.index_version.slice(0, 10)}</header>
      <small>Map · {map}</small>
      {Object.entries({ Encoder: status.encoder, Reranker: status.reranker }).map(([label, m]) => (
        <section className="model" key={label}>
          <h3>{label}</h3>
          {!m ? (
            "Disabled"
          ) : (
            <>
              <p>{m.model === "offline-feature-hash" ? "Offline token hashing" : m.model}</p>
              <small>
                Revision {m.revision?.slice(0, 12)} {m.dimension && "· " + m.dimension + " dimensions"}
              </small>
              <small>
                {m.device?.toUpperCase() ??
                  (m.model === "offline-feature-hash" ? "CPU" : "Awaiting inference")}{" "}
                {m.fallback}
              </small>
            </>
          )}
        </section>
      ))}
      {status.cuda && (
        <p>
          CUDA memory · {status.cuda.allocated_mib.toFixed()} MiB in use · {status.cuda.peak_mib.toFixed()}{" "}
          MiB peak
        </p>
      )}
      {status.demo && status.learning && <DemoReplay data={data} />}
      {status.learning ? <Training data={data} /> : <p role="alert">Feedback storage unavailable. Standard search remains available.</p>}
    </>
  );
}
