import { useEffect, useState } from "react";
import { getHistory } from "../api.js";
import { useResearch } from "../state/ResearchContext.jsx";

const SETS = {
  IN: [["NIFTY 50", "^NSEI", "NSE"], ["SENSEX", "^BSESN", "BSE"], ["NIFTY BANK", "^NSEBANK", "NSE"]],
  US: [["S&P 500", "^GSPC", "US"], ["Nasdaq", "^IXIC", "US"], ["Dow Jones", "^DJI", "US"]],
};

/** Index levels from the latest daily bar. An index that fails to load is left out. */
export default function IndexStrip() {
  const { market } = useResearch();
  const [rows, setRows] = useState([]);
  useEffect(() => {
    let live = true;
    setRows([]);
    const set = SETS[market === "US" ? "US" : "IN"];
    Promise.allSettled(set.map(([, s, m]) => getHistory(s, m, "6mo", "1d"))).then((out) => {
      if (!live) return;
      setRows(out.flatMap((r, i) => {
        const bars = r.value?.bars;
        if (!(bars?.length > 1)) return [];
        const last = bars.at(-1), prev = bars.at(-2);
        return [{ name: set[i][0], value: last.close, date: last.date, chg: (last.close / prev.close - 1) * 100 }];
      }));
    });
    return () => { live = false; };
  }, [market]);
  if (!rows.length) return null;
  return (
    <div className="no-print border-b border-line bg-white">
      <ul aria-label="Market indices" className="num mx-auto flex max-w-[1320px] gap-8 overflow-x-auto whitespace-nowrap px-4 py-2 text-[13px] sm:px-6">
        {rows.map((r) => (
          <li key={r.name} title={`Daily close ${r.date}, may be delayed`}>
            <span className="text-muted">{r.name}</span>{" "}
            <b>{r.value.toLocaleString("en-IN", { maximumFractionDigits: 2 })}</b>{" "}
            <span className={r.chg >= 0 ? "text-gain" : "text-loss"}>{r.chg >= 0 ? "▲" : "▼"} {Math.abs(r.chg).toFixed(2)}%</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
