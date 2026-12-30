import { QUICK_PICKS } from "../format.js";
import { useResearch } from "../state/ResearchContext.jsx";
import { Card, Empty } from "./ui.jsx";

/** Shown on stock pages before a company has been chosen. */
export default function NoStock({ title = "Choose a company to begin" }) {
  const { market, selectStock } = useResearch();
  return (
    <Card>
      <Empty title={title} text="Search by company name or ticker in the bar above, or start with one of these."
             action={
               <div className="flex flex-wrap justify-center gap-2">
                 {QUICK_PICKS[market].map((p) => (
                   <button key={p.symbol} type="button" onClick={() => selectStock(p)}
                           className="rounded-full border border-line bg-white px-3.5 py-1.5 text-sm hover:border-accent">
                     <span className="num font-semibold">{p.symbol.replace(/\.(NS|BO)$/, "")}</span><span className="ml-1.5 text-muted">{p.name}</span>
                   </button>
                 ))}
               </div>
             } />
    </Card>
  );
}
