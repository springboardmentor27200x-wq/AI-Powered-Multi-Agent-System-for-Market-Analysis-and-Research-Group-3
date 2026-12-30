import Icon from "./Icon.jsx";
import { ROUTES } from "../lib/router.js";
import { useResearch } from "../state/ResearchContext.jsx";

const DOT = { success: "bg-gain", partial: "bg-warn", failed: "bg-loss", unavailable: "bg-faint" };

export function Brand() {
  return (
    <div className="flex items-center gap-2.5">
      <img src="/favicon.svg" alt="" className="h-8 w-8" />
      <span className="text-base font-bold leading-tight">MarketPulse<span className="block text-[11px] font-normal opacity-70">Analyze. Research. Invest.</span></span>
    </div>
  );
}

/** Compact left rail on desktop, a scrolling tab bar on small screens. */
export default function Sidebar({ path }) {
  const { results } = useResearch();
  return (
    <aside className="side no-print border-b border-line lg:fixed lg:inset-y-0 lg:left-0 lg:z-30 lg:w-52 lg:border-b-0 lg:border-r">
      <a href="#/overview" className="hidden px-4 py-4 lg:block"><Brand /></a>
      <nav aria-label="Main navigation" className="flex gap-1 overflow-x-auto px-2 py-1.5 lg:flex-col">
        {ROUTES.map((r) => {
          const status = r.agent ? results[r.agent]?.status : null;
          return (
            <a key={r.path} href={`#${r.path}`} aria-current={path === r.path ? "page" : undefined}
               className="tab flex shrink-0 items-center gap-2.5 whitespace-nowrap rounded-md px-3 py-2 text-[13px] font-medium">
              <Icon name={r.icon} size={16} /><span className="flex-1">{r.label}</span>
              {status && <><span aria-hidden="true" className={`h-1.5 w-1.5 rounded-full ${DOT[status] ?? DOT.unavailable}`} /><span className="sr-only">({status})</span></>}
            </a>
          );
        })}
      </nav>
    </aside>
  );
}
