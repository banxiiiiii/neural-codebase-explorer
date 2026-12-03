import type { DiagnosticsResponse, ParserDiagnostic, ScanDiagnostic } from "./api.js";

function Findings({ records, counts, truncated }: {
  records: (ParserDiagnostic | ScanDiagnostic)[];
  counts: Partial<Record<string, number>>;
  truncated: boolean;
}) {
  const total = Object.values(counts).reduce<number>((sum, count) => sum + (count ?? 0), 0);
  return <>
    <p>{total ? `${total} findings` : "No findings"}</p>
    {total > 0 && <ul>{Object.entries(counts).sort().map(([code, count]) =>
      <li key={code}>{code.replaceAll("_", " ")}: {count}</li>)}</ul>}
    {truncated && <p>Showing {records.length} findings; totals include records beyond this limit.</p>}
    <ul>{records.map((record, index) => <li key={index}>
      <strong>{record.file_path}</strong>
      {"start_line" in record && ` · L${record.start_line}–${record.end_line}`}
      {"symbol_name" in record && record.symbol_name && ` · ${record.symbol_name}`}
      {`: ${record.message}`}
    </li>)}</ul>
  </>;
}

export function DiagnosticsPanel({ response }: { response: DiagnosticsResponse }) {
  return <details className="diagnostics">
    <summary>{response.scope === "job" ? "Last indexing attempt" : "Indexed source details"}</summary>
    {response.job_status && <p>Attempt status: {response.job_status.toLowerCase()}</p>}
    {!response.report && <p>Diagnostics unavailable for this index. Reindex to collect details.</p>}
    {response.report && <>
      <h3>Scanner</h3>
      {response.report.scanner ? <>
        <p>{response.report.scanner.accepted_files} files accepted
          {response.report.scanner.complete ? "" : " · Incomplete scan"}</p>
        <Findings {...response.report.scanner} />
      </> : <p>Scanner details unavailable.</p>}
      <h3>Parser</h3>
      {response.report.parser ? <Findings {...response.report.parser} />
        : <p>Parser details unavailable.</p>}
    </>}
  </details>;
}
