import { formatDate, formatMetric } from "../format.js";
import FindingExplanation from "./FindingExplanation.jsx";
import Icon from "./Icon.jsx";

export function Card({ className = "", children, ...rest }) {
  return <section className={`rounded-xl border border-line bg-white shadow-card ${className}`} {...rest}>{children}</section>;
}

export function CardHeader({ title, subtitle, action }) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3 border-b border-line px-5 py-3.5">
      <div className="min-w-0">
        <h2 className="text-[15px] font-semibold">{title}</h2>
        {subtitle && <p className="mt-0.5 text-sm text-muted">{subtitle}</p>}
      </div>
      {action}
    </div>
  );
}

export function PageHeader({ title, description, actions }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {description && <p className="mt-1 max-w-2xl text-sm text-muted">{description}</p>}
      </div>
      {actions}
    </div>
  );
}

const TONE = {
  neutral: "bg-canvas text-muted", gain: "bg-gain-soft text-gain", loss: "bg-loss-soft text-loss",
  warn: "bg-warn-soft text-warn", accent: "bg-accent-soft text-accent",
};
export function Pill({ tone = "neutral", children, className = "" }) {
  return <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${TONE[tone]} ${className}`}>{children}</span>;
}

const STATUS = {
  success: ["gain", "Complete"], partial: ["warn", "Partial data"], failed: ["loss", "Failed"], unavailable: ["neutral", "Unavailable"],
};
export function StatusPill({ status }) {
  const [tone, text] = STATUS[status] ?? STATUS.unavailable;
  return <Pill tone={tone}>{text}</Pill>;
}

/** Consistent metric tile: fixed height, label, value, optional note. */
export function MetricCard({ label, value, note, tone }) {
  const valueTone = tone === "gain" ? "text-gain" : tone === "loss" ? "text-loss" : tone === "warn" ? "text-warn" : "text-ink";
  return (
    <div className="flex min-h-[104px] flex-col justify-between rounded-xl border border-line bg-white px-4 py-3.5 shadow-card">
      <p className="text-[13px] text-muted">{label}</p>
      <p className={`num mt-1 text-2xl font-semibold tracking-tight ${valueTone}`}>{value}</p>
      <p className="mt-1 min-h-[16px] text-xs text-faint">{note ?? ""}</p>
    </div>
  );
}

export function MetricGrid({ items, metrics, currency, labels = {}, cols = "lg:grid-cols-4" }) {
  const shown = items.filter(({ key }) => metrics?.[key]);
  return (
    <div className={`grid grid-cols-2 gap-4 ${cols}`}>
      {shown.map(({ key, label, tone }) => (
        <MetricCard key={key} label={label ?? labels[key] ?? key}
                    value={metrics[key].value == null && /^Not applicable/.test(metrics[key].note ?? "") ? "N/A" : formatMetric(metrics[key], currency)}
                    note={metrics[key].note} tone={tone} />
      ))}
    </div>
  );
}

export function Segmented({ label, options, value, onChange, size = "md" }) {
  const pad = size === "sm" ? "px-2.5 py-1 text-xs" : "px-3 py-1.5 text-sm";
  return (
    <div role="group" aria-label={label} className="inline-flex rounded-lg border border-line bg-canvas p-0.5">
      {options.map((o) => {
        const id = o.id ?? o;
        const active = value === id;
        return (
          <button key={id} type="button" aria-pressed={active} onClick={() => onChange(id)}
                  className={`rounded-md font-medium transition-colors ${pad} ${active ? "bg-white text-ink shadow-card" : "text-muted hover:text-ink"}`}>
            {o.label ?? o}
          </button>
        );
      })}
    </div>
  );
}

export function Chip({ active, onClick, children }) {
  return (
    <button type="button" aria-pressed={active} onClick={onClick}
            className={`rounded-full border px-3 py-1 text-xs font-medium transition-colors ${
              active ? "border-navy bg-navy text-white" : "border-line bg-white text-muted hover:border-faint"}`}>
      {children}
    </button>
  );
}

export function Button({ variant = "secondary", className = "", children, ...rest }) {
  const style = {
    primary: "bg-navy text-white hover:bg-navy-hover",
    secondary: "border border-line bg-white text-ink hover:border-faint",
    ghost: "text-muted hover:text-ink",
  }[variant];
  return (
    <button type="button" {...rest}
            className={`inline-flex items-center justify-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${style} ${className}`}>
      {children}
    </button>
  );
}

export function Skeleton({ className = "" }) {
  return <div aria-hidden="true" className={`animate-pulse rounded-lg bg-canvas ${className}`} />;
}

export function Empty({ title, text, action, icon = "search" }) {
  return (
    <div className="flex flex-col items-center px-6 py-14 text-center">
      <span className="flex h-11 w-11 items-center justify-center rounded-full bg-accent-soft text-accent"><Icon name={icon} size={20} /></span>
      <h2 className="mt-4 text-base font-semibold">{title}</h2>
      {text && <p className="mt-1 max-w-md text-sm text-muted">{text}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

export function ErrorNote({ children }) {
  return <p role="alert" className="rounded-lg border border-loss/30 bg-loss-soft px-4 py-3 text-sm text-loss">{children}</p>;
}

const KIND = { fact: ["Fact", "bg-canvas text-muted"], calculated: ["Calculated", "bg-accent-soft text-accent"], interpretation: ["Interpretation", "bg-warn-soft text-warn"] };
const DOT = { high: "bg-loss", medium: "bg-warn", low: "bg-faint", info: "bg-line" };

/** Findings, tagged so facts, calculations and interpretation stay distinguishable. */
export function Findings({ findings, title = "Findings", limit }) {
  const list = limit ? (findings ?? []).slice(0, limit) : findings;
  if (!list?.length) return null;
  return (
    <Card>
      <CardHeader title={title} />
      <ul className="divide-y divide-line">
        {list.map((f, i) => {
          const [text, style] = KIND[f.kind] ?? KIND.fact;
          return (
            <li key={i} className="flex items-start gap-3 px-5 py-3 text-sm">
              <span aria-hidden="true" className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${DOT[f.severity] ?? DOT.info}`} />
              <span className="min-w-0 flex-1">
                {f.statement}
                <FindingExplanation text={f.statement} />
                {f.severity && f.severity !== "info" && <span className="sr-only"> (severity: {f.severity})</span>}
              </span>
              <span className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] font-medium ${style}`}>{text}</span>
            </li>
          );
        })}
      </ul>
    </Card>
  );
}

export function Limitations({ items, error }) {
  if (!items?.length && !error) return null;
  return (
    <Card>
      <CardHeader title="Limitations and data gaps" />
      <div className="px-5 py-3">
        {error && <p className="mb-2 text-sm text-loss">{error}</p>}
        <ul className="list-disc space-y-1 pl-5 text-sm text-muted">{(items ?? []).map((l, i) => <li key={i}>{l}</li>)}</ul>
      </div>
    </Card>
  );
}

export function SourceList({ sources }) {
  if (!sources?.length) return null;
  return (
    <Card>
      <CardHeader title="Sources" />
      <ul className="divide-y divide-line">
        {sources.map((s, i) => (
          <li key={`${s.url}-${i}`} className="flex flex-wrap items-baseline gap-x-3 gap-y-0.5 px-5 py-2.5 text-sm">
            {s.url
              ? <a href={s.url} target="_blank" rel="noopener noreferrer" className="font-medium text-accent hover:underline">{s.title}</a>
              : <span className="font-medium">{s.title}</span>}
            <span className="text-xs text-faint">{s.published_at ? `published ${formatDate(s.published_at)} · ` : ""}retrieved {formatDate(s.retrieved_at)}</span>
          </li>
        ))}
      </ul>
    </Card>
  );
}

export function Disclaimer() {
  return <p className="pb-2 text-xs text-faint">A research aid, not investment advice. Indicators and ratios describe the past; interpretations are rule-based summaries of the numbers and may be wrong.</p>;
}
