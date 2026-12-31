// frontend/src/components/DashboardAddons.jsx
import React, { useState } from "react";

// 1. Audio Summary Button (Uses Browser TTS — Hindi / English)
export function AudioSummaryButton({ text = "TCS shows strong fundamentals with moderate risk." }) {
  const [speaking, setSpeaking] = useState(false);

  const toggleSpeak = (lang = "en-IN") => {
    if (speaking) {
      window.speechSynthesis.cancel();
      setSpeaking(false);
      return;
    }
    const utter = new SpeechSynthesisUtterance(text);
    utter.lang = lang;
    utter.onend = () => setSpeaking(false);
    setSpeaking(true);
    window.speechSynthesis.speak(utter);
  };

  return (
    <button
      onClick={() => toggleSpeak("en-IN")}
      className="flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
    >
      {speaking ? "⏹ Stop Audio" : "🔊 Audio Summary"}
    </button>
  );
}

// 2. Risk Profile Selector
export function RiskProfileSelector({ value, onChange }) {
  return (
    <select
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className="rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs text-amber-300 focus:outline-none"
    >
      <option value="Conservative">Risk: Conservative</option>
      <option value="Moderate">Risk: Moderate</option>
      <option value="Aggressive">Risk: Aggressive</option>
    </select>
  );
}

// 3. Peer Comparison Quick Table
export function PeerCompareCard({ data }) {
  if (!data?.primary || !data?.peer) return null;
  const rows = [
    { label: "Price", p: data.primary.price, q: data.peer.price },
    { label: "P/E", p: data.primary.pe_ratio, q: data.peer.pe_ratio },
    { label: "ROE", p: data.primary.roe, q: data.peer.roe },
    { label: "Net Margin", p: data.primary.net_margin, q: data.peer.net_margin },
  ];
  return (
    <div className="rounded-xl border border-slate-700 bg-slate-900 p-4">
      <h3 className="mb-3 text-sm font-semibold text-white">
        {data.primary.ticker} vs {data.peer.ticker} Quick Compare
      </h3>
      <table className="w-full text-left text-xs text-slate-300">
        <thead>
          <tr className="border-b border-slate-700 text-slate-400">
            <th className="py-1.5">Metric</th>
            <th className="py-1.5 text-sky-400">{data.primary.ticker}</th>
            <th className="py-1.5 text-amber-400">{data.peer.ticker}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.label} className="border-b border-slate-800">
              <td className="py-1.5">{r.label}</td>
              <td className="py-1.5">{r.p ?? "N/A"}</td>
              <td className="py-1.5">{r.q ?? "N/A"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// 4. Alerts & Automation Card
export function AlertsPanel({ alerts = [], onAddAlert, ticker = "TCS" }) {
  const [condition, setCondition] = useState("Price > 2550");
  return (
    <div className="rounded-xl border border-slate-700 bg-slate-900 p-4">
      <h3 className="mb-2 text-sm font-semibold text-white">Active Alerts ({alerts.length})</h3>
      <ul className="mb-3 space-y-1 text-xs text-slate-300">
        {alerts.map((a) => (
          <li key={a.id} className="flex items-center justify-between rounded bg-slate-800 px-2.5 py-1.5">
            <span>
              <b>{a.ticker}:</b> {a.condition}
            </span>
            <span className="text-emerald-400">● Active</span>
          </li>
        ))}
      </ul>
      <div className="flex gap-2">
        <input
          value={condition}
          onChange={(e) => setCondition(e.target.value)}
          className="flex-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs text-white"
        />
        <button
          onClick={() => onAddAlert?.({ ticker, condition })}
          className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-500"
        >
          + Add Alert
        </button>
      </div>
    </div>
  );
}