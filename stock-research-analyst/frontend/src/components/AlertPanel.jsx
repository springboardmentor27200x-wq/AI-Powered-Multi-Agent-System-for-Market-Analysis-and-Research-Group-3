import { useEffect, useState } from "react";
import { checkAlerts, createAlert, deleteAlert, getAlertEvents, getAlerts, setAlertActive } from "../api.js";
import { formatDateTime } from "../format.js";
import { Button, Card, CardHeader, ErrorNote } from "./ui.jsx";

const LABELS = { price_above: "Price at or above", price_below: "Price at or below", rise_pct: "Daily rise of at least (%)", fall_pct: "Daily fall of at least (%)" };
const field = "rounded-lg border border-line bg-white px-3 py-1.5 text-sm";

export default function AlertPanel({ saved }) {
  const [rules, setRules] = useState(null);
  const [events, setEvents] = useState([]);
  const [form, setForm] = useState({ ticker: "", condition: "price_above", threshold: "" });
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const load = () => Promise.all([getAlerts(), getAlertEvents()]).then(([r, e]) => { setRules(r); setEvents(e); });
  useEffect(() => { load().catch((e) => setError(e.message)); }, [saved]);

  async function act(fn) {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await fn();
      await load();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  const tickers = (saved ?? []).map((s) => s.ticker);
  const ticker = tickers.includes(form.ticker) ? form.ticker : tickers[0];
  const shown = (rules ?? []).filter((r) => tickers.includes(r.ticker));

  return (
    <Card>
      <CardHeader title="Price alerts" subtitle="Checked only when you press Check now, against the latest daily price, which may be delayed or, during market hours, not yet the close. These are not live alerts."
                  action={<Button disabled={busy || !shown.some((r) => r.active)} onClick={() => act(async () => {
                    const r = await checkAlerts();
                    setMessage(`Checked ${r.checked}, triggered ${r.triggered}${r.failed ? `, ${r.failed} without a recent price` : ""}.`);
                  })}>{busy ? "Working…" : "Check now"}</Button>} />
      <div className="space-y-3 p-5">
        {tickers.length === 0 ? <p className="text-sm text-muted">Add a stock to your watchlist to create an alert.</p> : (
          <form className="flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); act(async () => { await createAlert({ ticker, condition: form.condition, threshold: Number(form.threshold) }); setForm({ ...form, threshold: "" }); }); }}>
            <select aria-label="Stock" className={field} value={ticker} onChange={(e) => setForm({ ...form, ticker: e.target.value })}>{tickers.map((t) => <option key={t}>{t}</option>)}</select>
            <select aria-label="Condition" className={field} value={form.condition} onChange={(e) => setForm({ ...form, condition: e.target.value })}>{Object.entries(LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
            <input aria-label="Threshold" type="number" min="0.01" step="any" required placeholder="Value" className={`${field} w-32`} value={form.threshold} onChange={(e) => setForm({ ...form, threshold: e.target.value })} />
            <Button variant="primary" type="submit" disabled={busy}>Add alert</Button>
          </form>
        )}
        {error && <ErrorNote>{error}</ErrorNote>}
        {message && <p role="status" className="text-sm text-muted">{message}</p>}
        {rules === null && !error && <p className="text-sm text-muted">Loading alerts…</p>}
        {rules && shown.length === 0 && <p className="text-sm text-muted">No alerts yet.</p>}
        <ul className="divide-y divide-line text-sm">
          {shown.map((r) => (
            <li key={r.id} className="flex flex-wrap items-center gap-3 py-2">
              <span className="flex-1"><b>{r.ticker}</b> {LABELS[r.condition]} {r.threshold}
                <span className="block text-xs text-muted">{r.active ? "Active" : "Off"}{r.last_checked_at && ` · checked ${formatDateTime(r.last_checked_at)}`}{r.last_price_date && ` · price of ${r.last_price_date}`}{r.last_error && ` · ${r.last_error}`}</span></span>
              <Button variant="ghost" disabled={busy} onClick={() => act(() => setAlertActive(r.id, !r.active))}>{r.active ? "Turn off" : "Turn on"}</Button>
              <Button variant="ghost" disabled={busy} onClick={() => act(() => deleteAlert(r.id))}>Delete</Button>
            </li>
          ))}
        </ul>
        <h3 className="text-sm font-semibold">Alert history</h3>
        {events.length === 0 ? <p className="text-sm text-muted">No alert has triggered.</p> : (
          <ul className="space-y-1 text-sm">
            {events.map((e) => <li key={e.id}><b>{e.ticker}</b> {LABELS[e.condition]} {e.threshold}: price {e.close} ({e.change_pct}%) on {e.price_date}. <span className="text-xs text-muted">Triggered {formatDateTime(e.triggered_at)}</span></li>)}
          </ul>
        )}
      </div>
    </Card>
  );
}
