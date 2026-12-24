import { useEffect, useRef, useState } from "react";
import { select } from "d3-selection";
import { zoom, zoomIdentity, zoomTransform } from "d3-zoom";
import { api } from "./api.js";
import type { CodeMap, MapPoint, SearchResponse, SourceRef } from "./api.js";
import type { OpenLinked } from "./explorer.js";

const colors = ["#62ddd1", "#b39afc", "#f19e72", "#79adff", "#f7d371", "#ed93c3"];
export function layout(points: MapPoint[]) {
  const extent = (values: number[]) => {
    const a = Math.min(...values),
      b = Math.max(...values);
    return (x: number) => (b === a ? 0.5 : (x - a) / (b - a));
  };
  const x = extent(points.map((p) => p.x)),
    y = extent(points.map((p) => p.y));
  return points.map((p) => ({ p, x: 32 + x(p.x) * 416, y: 36 + y(p.y) * 268 }));
}

function Plot({
  points,
  selected,
  matches,
  pick,
}: {
  points: MapPoint[];
  selected?: string;
  matches: Set<string>;
  pick: (p: MapPoint) => void;
}) {
  const ref = useRef<HTMLCanvasElement>(null);
  const [hover, setHover] = useState<MapPoint>();
  const controls = useRef<(n: number) => void>(() => {});
  useEffect(() => {
    const canvas = ref.current!,
      ctx = canvas.getContext("2d")!;
    const layer = select(canvas);
    const pos = layout(points).sort(
      (a, b) => Number(matches.has(a.p.symbol_id)) - Number(matches.has(b.p.symbol_id)),
    );
    const behavior = zoom<HTMLCanvasElement, unknown>()
      .extent(
        () =>
          [
            [0, 0],
            [canvas.clientWidth, canvas.clientHeight],
          ] as [[number, number], [number, number]],
      )
      .scaleExtent([1, 16])
      .on("zoom", (e) => paint(e.transform));
    let transform = zoomIdentity;
    function paint(t: typeof zoomIdentity) {
      transform = zoomIdentity
        .translate((t.x * 480) / canvas.clientWidth, (t.y * 340) / canvas.clientHeight)
        .scale(t.k);
      t = transform;
      ctx.setTransform(2, 0, 0, 2, 0, 0);
      ctx.clearRect(0, 0, 480, 340);
      for (const item of pos) {
        const x = t.applyX(item.x),
          y = t.applyY(item.y),
          p = item.p;
        const hit = matches.has(p.symbol_id),
          active = p.symbol_id === selected;
        const color = p.cluster < 0 ? "#8da597" : colors[p.cluster % colors.length];
        ctx.beginPath();
        ctx.arc(x, y, hit ? 6 : 3.5, 0, Math.PI * 2);
        ctx.fillStyle = hit ? "#ddffc1" : color;
        ctx.globalAlpha = active || hit ? 1 : 0.65;
        ctx.fill();
        ctx.globalAlpha = 1;
        if (active || hit) {
          ctx.beginPath();
          ctx.arc(x, y, active ? 13 : 9, 0, Math.PI * 2);
          ctx.strokeStyle = active ? "#ffffff" : "#98d993";
          ctx.lineWidth = active ? 2.5 : 1;
          ctx.stroke();
        }
      }
    }
    function nearest(event: MouseEvent) {
      const rect = canvas.getBoundingClientRect();
      const mx = ((event.clientX - rect.left) * 480) / rect.width,
        my = ((event.clientY - rect.top) * 340) / rect.height;
      let found: MapPoint | undefined,
        best = 14;
      for (const v of pos) {
        const d = Math.hypot(transform.applyX(v.x) - mx, transform.applyY(v.y) - my);
        if (d <= best) {
          found = v.p;
          best = d;
        }
      }
      return found;
    }
    layer
      .call(behavior)
      .on("mousemove.point", (e) => setHover(nearest(e)))
      .on("mouseleave.point", () => setHover(undefined))
      .on("click.point", (e) => {
        const point = nearest(e);
        if (point) pick(point);
      });
    paint(zoomTransform(canvas));
    controls.current = (n) =>
      n ? layer.call(behavior.scaleBy, n) : layer.call(behavior.transform, zoomIdentity);
    return () => {
      layer.on(".zoom", null).on(".point", null);
    };
  }, [points, selected, matches, pick]);
  return (
    <>
      <canvas
        ref={ref}
        width={960}
        height={680}
        aria-label="Repository layout. Select any symbol in the list below."
      />
      <div className="plot-controls">
        <button aria-label="Zoom in" onClick={() => controls.current(1.5)}>
          +
        </button>
        <button aria-label="Zoom out" onClick={() => controls.current(0.67)}>
          −
        </button>
        <button onClick={() => controls.current(0)}>Reset</button>
        <small>{hover ? hover.symbol_name : "Drag to pan · Scroll to zoom"}</small>
      </div>
    </>
  );
}

export function RepositoryMap({
  data,
  selected,
  choose,
}: {
  data: SearchResponse;
  selected?: SourceRef;
  choose: OpenLinked;
}) {
  const [map, setMap] = useState<CodeMap>();
  const [attempt, retry] = useState(0);
  const [filter, setFilter] = useState("");
  useEffect(() => {
    let alive = true,
      timer: ReturnType<typeof setTimeout>;
    setMap(undefined);
    async function load(force = false) {
      try {
        const next = await api.map(data, force);
        if (!alive) return;
        setMap(next);
        if (next.state === "pending" || next.state === "busy") timer = setTimeout(load, 800);
      } catch {
        if (alive) setMap({ ...data, state: "failed" });
      }
    }
    void load(attempt > 0);
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [data, attempt]);
  const refresh = (
    <button className="secondary" onClick={() => retry((n) => n + 1)}>
      Retry map
    </button>
  );
  if (map?.state === "failed")
    return <p role="alert">Map unavailable. Check the index or run a new search. {refresh}</p>;
  if (map?.state !== "ready") return <p role="status">Preparing repository map…</p>;
  if (!map.points.length) return <p>No indexed symbols.</p>;
  const hits = new Map(data.results.map((r) => [r.symbol_id, r]));
  const pick = (point: MapPoint) => choose(map, hits.get(point.symbol_id) ?? point);
  const groups = new Set(map.points.filter((p) => p.cluster >= 0).map((p) => p.cluster));
  return (
    <>
      <header>
        <strong>{map.points.length} symbols</strong> · {groups.size} groups · {hits.size} matches
      </header>
      {selected && (
        <p className="selection">
          ◎ {selected.symbol_name} · {selected.file_path}
        </p>
      )}
      <Plot points={map.points} matches={new Set(hits.keys())} selected={selected?.symbol_id} pick={pick} />
      <p className="caption">◎ Selected · ◉ Match · Gray dots are ungrouped</p>
      <div className="cluster-key">
        {Array.from(groups)
          .sort((a, b) => a - b)
          .map((id) => (
            <span key={id} style={{ color: colors[id % colors.length] }}>
              ● Group {id + 1}
            </span>
          ))}
      </div>
      <p className="caption">
        {map.method} · {map.build_ms.toFixed(0)} ms ·{" "}
        {map.encoder === "offline-feature-hash" ? "Token hashing" : map.encoder}
      </p>
      {map.method.startsWith("Projection unavailable") && refresh}
      <input
        aria-label="Filter symbol list"
        placeholder="Find a symbol or file"
        value={filter}
        onChange={(e) => setFilter(e.target.value)}
      />
      <div className="symbol-list">
        {map.points
          .filter((p) => (p.symbol_name + " " + p.file_path).toLowerCase().includes(filter.toLowerCase()))
          .sort((a, b) => a.symbol_name.localeCompare(b.symbol_name))
          .map((p) => (
            <button
              key={p.symbol_id}
              aria-pressed={p.symbol_id === selected?.symbol_id}
              onClick={() => pick(p)}
            >
              {hits.has(p.symbol_id) ? "◉ " : ""}
              {p.symbol_name}
              <small>
                {p.file_path} · L{p.start_line}
                {p.cluster >= 0 && " · Group " + (p.cluster + 1)}
              </small>
            </button>
          ))}
      </div>
    </>
  );
}
