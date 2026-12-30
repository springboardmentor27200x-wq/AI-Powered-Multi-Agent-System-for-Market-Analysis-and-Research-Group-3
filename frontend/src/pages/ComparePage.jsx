import { useEffect, useState } from "react";
import { compareReports, getAssistantReports } from "../api.js";
import { formatDateTime } from "../format.js";
import { Card, CardHeader } from "../components/ui.jsx";

const TITLES = { fundamental: "Fundamentals", technical: "Technical indicators", risk: "Risk", news: "News sentiment" };

function Bar({ raw, max }) {
  if (typeof raw !== "number" || !max) return null;
  return <div aria-hidden="true" className="mt-1 h-1.5 rounded bg-canvas"><div className={`h-1.5 rounded ${raw < 0 ? "bg-loss" : "bg-navy"}`} style={{ width: `${(Math.abs(raw) / max) * 100}%` }} /></div>;
}

export default function ComparePage() {
  const [reports, setReports] = useState(null);
  const [picked, setPicked] = useState([]);
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    // Newest report for each company.
    getAssistantReports().then((r) => setReports(r.filter((x, i) => r.findIndex((y) => y.ticker === x.ticker) === i)))
      .catch((e) => { setReports([]); setError(e.message); });
  }, []);

  function toggle(id) {
    setData(null);
    setError("");
    setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id].slice(0, 4)));
  }

  async function run() {
    setBusy(true);
    setError("");
    try {
      setData(await compareReports(picked));
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold">Compare companies</h1>
        <p className="text-sm text-muted">Built from your newest saved report for each company. Differences are not investment recommendations.</p>
      </div>
      {reports === null ? <p className="text-sm text-muted">Loading reports…</p> : reports.length < 2 ? (
        <Card className="p-6 text-sm">{error || <>Comparison needs reports for at least two companies. <a href="#/research" className="text-accent">Run research</a>.</>}</Card>
      ) : (
        <Card className="p-5">
          <fieldset disabled={busy} className="flex flex-wrap gap-2">
            <legend className="mb-2 text-sm font-medium">Choose 2 to 4 companies</legend>
            {reports.map((r) => (
              <label key={r.task_id} className="flex cursor-pointer items-center gap-2 rounded-lg border border-line px-3 py-2 text-sm">
                <input type="checkbox" checked={picked.includes(r.task_id)} disabled={!picked.includes(r.task_id) && picked.length === 4} onChange={() => toggle(r.task_id)} />
                {r.ticker} <span className="text-xs text-muted">{r.market}</span>
              </label>
            ))}
          </fieldset>
          <button type="button" onClick={run} disabled={busy || picked.length < 2} className="mt-4 rounded-lg bg-navy px-5 py-2 text-sm font-semibold disabled:opacity-50">{busy ? "Comparing…" : "Compare"}</button>
          {error && <p role="alert" className="mt-3 text-sm text-loss">{error}</p>}
        </Card>
      )}
      {data && (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {data.companies.map((c) => (
              <Card key={c.ticker} className="p-4 text-sm">
                <p className="font-semibold">{c.company || c.ticker}</p>
                <p className="text-muted">{c.ticker} · {c.market} · {c.currency ?? "currency not recorded"}</p>
                <p className="text-xs text-faint">{c.period} to {formatDateTime(c.generated_at)}{c.fiscal_year && ` · FY${c.fiscal_year}`}</p>
              </Card>
            ))}
          </div>
          {data.sections.map((s) => (
            <Card key={s.id}>
              <CardHeader title={TITLES[s.id]} />
              {s.warnings.map((w) => <p key={w} className="px-5 pt-3 text-sm text-warn">{w}</p>)}
              <div className="overflow-x-auto">
                <table className="w-full min-w-[560px] text-sm">
                  <thead><tr className="text-left text-muted"><th className="px-5 py-2 font-medium">Metric</th>{data.companies.map((c) => <th key={c.ticker} className="px-3 py-2 font-medium">{c.ticker}</th>)}</tr></thead>
                  <tbody>
                    {s.rows.map((r) => {
                      const max = r.comparable ? Math.max(...r.values.map((v) => Math.abs(v.raw ?? 0))) : 0;
                      return (
                        <tr key={r.name} className="border-t border-line align-top">
                          <th className="px-5 py-2 text-left font-medium">{r.label}<span className={`block text-xs font-normal ${r.reason ? "text-warn" : "text-faint"}`}>{r.reason ? `Not comparable. ${r.reason}` : r.note}</span></th>
                          {r.values.map((v, i) => <td key={i} className="num px-3 py-2">{v.display ?? <span className="text-faint">Not available</span>}<Bar raw={v.raw} max={max} /></td>)}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </Card>
          ))}
        </>
      )}
    </div>
  );
}
