import React, { useState } from 'react';
import { Download, Printer, AlertTriangle, ChevronDown, ChevronUp } from 'lucide-react';

/* ---------- Theme (same palette as Dashboard.jsx) ---------- */
const C = {
  bg: '#0f172a', card: '#1e293b', nav: '#0b1120', line: '#334155',
  text: '#f8fafc', soft: '#e2e8f0', muted: '#94a3b8', dim: '#64748b',
  blue: '#3b82f6', green: '#34d399', amber: '#fbbf24', red: '#f87171', cyan: '#22d3ee',
};

const TAGS = {
  factual: { text: 'FACTUAL', color: '#34d399', bg: '#064e3b' },
  calculated: { text: 'CALCULATED', color: '#d8b4fe', bg: 'rgba(168,85,247,0.2)' },
  ai: { text: 'AI / RULE-BASED', color: '#93c5fd', bg: 'rgba(59,130,246,0.2)' },
};

const badgeStyle = (label) => {
  const l = String(label || '').toLowerCase();
  const bg = ['strong', 'uptrend', 'bullish', 'low', 'positive', 'buy'].includes(l)
    ? '#059669'
    : ['mixed', 'moderate', 'sideways', 'neutral', 'hold', 'hold / accumulate'].includes(l)
    ? '#d97706'
    : '#dc2626';
  return { backgroundColor: bg, color: '#fff', padding: '2px 8px', borderRadius: 4, fontSize: 11, fontWeight: 700, textTransform: 'lowercase' };
};

const PRINT_CSS = `
@media print {
  body * { visibility: hidden !important; }
  #report-print, #report-print * { visibility: visible !important; }
  #report-print { position: absolute; left: 0; top: 0; width: 100%; padding: 16px; background: #fff !important; }
  #report-print * { color: #111 !important; background: transparent !important; border-color: #bbb !important; box-shadow: none !important; }
  #report-print a { color: #1d4ed8 !important; text-decoration: underline !important; }
  #report-print section { break-inside: avoid; }
  .no-print { display: none !important; }
}`;

const show = (v) => (v === null || v === undefined || v === '' ? 'N/A' : v);
const pretty = (k) => String(k).replace(/_/g, ' ');
const money = (n) => Number(n).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const compactNum = new Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits: 2 });
const mdCell = (v) => String(show(v)).replace(/\|/g, '/').replace(/\n/g, ' ');
const mdRow = (cells) => `| ${cells.map(mdCell).join(' | ')} |`;
const mdTable = (head, rows) =>
  rows.length ? [mdRow(head), mdRow(head.map(() => '---')), ...rows.map(mdRow)].join('\n') : '- N/A';
const mdList = (items, empty = '- None') => (items && items.length ? items.map((i) => `- ${i}`).join('\n') : empty);

function overviewEntries(o = {}) {
  const order = ['name', 'ticker', 'symbol', 'market', 'sector', 'industry', 'country', 'exchange', 'currency', 'market_cap', 'website', 'analysis_period'];
  return order
    .filter((k) => o[k] !== undefined && o[k] !== null && o[k] !== '')
    .map((k) => [pretty(k), k === 'market_cap' && typeof o[k] === 'number' ? compactNum.format(o[k]) : o[k]]);
}

/* ---------- Markdown export: 11 sections ---------- */
function buildMarkdown(report) {
  const d = report.agent_details || {};
  const f = d.fundamental || {}, t = d.technical || {}, n = d.news || {}, r = d.risk || {};
  const ai = report.ai_interpretation || {};
  const fd = report.factual_data || {};
  const cm = report.calculated_metrics || {};
  const conflicts = ai.conflicting_findings || [];
  const sources = fd.sources || [];

  return `# Multi-Agent Stock Research Report: ${report.ticker} (${report.market})
Generated At: ${report.generated_at}
Overall Stance: ${report.stance} | Composite Score: ${report.composite_score}

> Every section is tagged: [FACTUAL] = data taken from a source, [CALCULATED] = deterministic math, [AI / RULE-BASED] = interpretation.

## 1. Supervisor Executive Summary [AI / RULE-BASED]
${ai.executive_summary || 'N/A'}

Agent ratings: Fundamental = ${show(ai.agent_breakdown?.fundamental)}, Technical = ${show(ai.agent_breakdown?.technical)}, News = ${show(ai.agent_breakdown?.news)}, Risk = ${show(ai.agent_breakdown?.risk)}

## 2. Company Overview [FACTUAL]
${mdList(overviewEntries(report.company_overview).map(([k, v]) => `${k}: ${v}`))}

## 3. Fundamental Analysis [CALCULATED + AI / RULE-BASED]
Rating: ${show(f.label)} | Status: ${show(f.status)}
${show(f.summary)}

${mdTable(
  ['Metric', 'Value', 'Source'],
  Object.entries(f.metrics || {}).map(([k, v]) => [k, v, f.metric_sources?.[k] || 'N/A'])
)}

Cross-check of calculated ratios against provider-reported values:
${mdTable(
  ['Metric', 'Calculated', 'Provider', 'Difference %', 'Agrees'],
  (f.reconciliation || []).map((x) => [x.metric, x.calculated, x.provider, x.diff_pct, x.agrees ? 'yes' : 'NO'])
)}

Insights:
${mdList(f.insights)}

## 4. Technical Analysis [CALCULATED + AI / RULE-BASED]
Trend: ${show(t.label)} | Status: ${show(t.status)}
${show(t.summary)}

${mdTable(['Indicator', 'Value'], Object.entries(t.metrics || {}))}

Insights:
${mdList(t.insights)}

## 5. News & Sentiment Summary [FACTUAL + AI / RULE-BASED]
Overall sentiment: ${show(n.label)} | Status: ${show(n.status)}
${show(n.summary)}

${mdTable(
  ['Headline', 'Source', 'Date', 'Sentiment', 'Link'],
  (n.articles || []).map((a) => [a.title, a.source, a.date, a.sentiment, a.url])
)}

Insights:
${mdList(n.insights)}

## 6. Risk Assessment [CALCULATED + AI / RULE-BASED]
Risk level: ${show(r.label)} | Status: ${show(r.status)}
${show(r.summary)}

${mdTable(['Risk metric', 'Value'], Object.entries(r.metrics || {}))}

Insights (includes illustrative 1-sigma range):
${mdList(r.insights)}

## 7. Conflicting Findings Across Agents [AI / RULE-BASED]
${mdList(conflicts, '- No cross-agent conflicts detected.')}

## 8. Factual Data Snapshot [FACTUAL]
- Latest Close: ${show(fd.latest_close)}
- Latest Volume: ${show(fd.latest_volume)}
- Analysis Period: ${show(fd.analysis_period)}
- Validated OHLCV Rows: ${show(fd.ohlcv_rows_validated)}

## 9. Calculated Composite Metrics [CALCULATED]
- Composite Score: ${show(cm.composite_score)}
- Fundamental Score: ${show(cm.fundamental_score)}
- Technical Score: ${show(cm.technical_score)}

## 10. Source Citations & Retrieval Timestamps [FACTUAL]
${mdList(
  sources.map((s) => `[${s.title}](${s.source_url}) (Type: ${s.source_type}, Published: ${s.published_at || 'N/A'}, Retrieved: ${s.retrieved_at})`)
)}

## 11. Data Limitations & Disclaimers
${mdList(report.limitations)}
`;
}

/* ---------- Small building blocks ---------- */
const box = { backgroundColor: C.bg, border: `1px solid ${C.line}`, borderRadius: 8, padding: 14 };
const th = { textAlign: 'left', padding: '6px 8px', color: C.muted, fontWeight: 600, fontSize: 12, borderBottom: `1px solid ${C.line}` };
const td = { padding: '6px 8px', fontSize: 12.5, color: C.soft, borderBottom: `1px solid ${C.line}`, fontFamily: 'monospace' };

function Section({ number, title, tag, children }) {
  const tags = Array.isArray(tag) ? tag : [tag];
  return (
    <section style={box}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8, marginBottom: 10 }}>
        <h3 style={{ margin: 0, fontSize: 15, color: C.text }}>{number}. {title}</h3>
        <div style={{ display: 'flex', gap: 6 }}>
          {tags.map((k) => (
            <span key={k} style={{ fontSize: 10, fontWeight: 700, padding: '2px 7px', borderRadius: 4, color: TAGS[k].color, backgroundColor: TAGS[k].bg }}>
              {TAGS[k].text}
            </span>
          ))}
        </div>
      </div>
      {children}
    </section>
  );
}

function Table({ head, rows }) {
  if (!rows.length) return <div style={{ fontSize: 12.5, color: C.dim }}>N/A</div>;
  return (
    <div style={{ overflowX: 'auto' }}>
      <table style={{ width: '100%', borderCollapse: 'collapse' }}>
        <thead>
          <tr>{head.map((h) => <th key={h} style={th}>{h}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>{row.map((cell, j) => <td key={j} style={td}>{show(cell)}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Bullets({ items, empty }) {
  if (!items || !items.length) return empty ? <div style={{ fontSize: 12.5, color: C.dim }}>{empty}</div> : null;
  return (
    <ul style={{ margin: '8px 0 0', paddingLeft: 20, fontSize: 12.5, color: C.soft, lineHeight: 1.7 }}>
      {items.map((it, i) => <li key={i}>{it}</li>)}
    </ul>
  );
}

function AgentLine({ agent }) {
  return (
    <div style={{ marginBottom: 10 }}>
      <span style={badgeStyle(agent.label)}>{show(agent.label)}</span>
      <span style={{ fontSize: 12, color: C.dim, marginLeft: 8 }}>status: {show(agent.status)}</span>
      <p style={{ margin: '8px 0 0', fontSize: 12.5, color: C.soft }}>{agent.summary}</p>
    </div>
  );
}

/* ---------- Main component ---------- */
export default function ReportView({ report, taskId }) {
  const [showTrace, setShowTrace] = useState(false);

  if (!report) {
    return (
      <div style={{ backgroundColor: C.card, borderRadius: 12, padding: '44px 20px', textAlign: 'center', color: C.dim }}>
        Search for a stock ticker to trigger the LangGraph Supervisor and generate a consolidated research report.
      </div>
    );
  }

  const d = report.agent_details || {};
  const f = d.fundamental || {}, t = d.technical || {}, n = d.news || {}, r = d.risk || {};
  const ai = report.ai_interpretation || {};
  const fd = report.factual_data || {};
  const cm = report.calculated_metrics || {};
  const conflicts = ai.conflicting_findings || [];
  const statuses = ai.agent_statuses || {};
  const trace = report.execution_trace || [];

  function downloadMarkdown() {
    const blob = new Blob([buildMarkdown(report)], { type: 'text/markdown;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${report.ticker}_Research_Report.md`;
    a.click();
    URL.revokeObjectURL(url);
  }

  const btn = { backgroundColor: C.bg, color: C.soft, border: `1px solid ${C.line}`, padding: '8px 12px', borderRadius: 8, fontSize: 12, fontWeight: 600, cursor: 'pointer', display: 'flex', alignItems: 'center', gap: 6 };

  return (
    <div style={{ backgroundColor: C.card, borderRadius: 12, padding: 20, display: 'flex', flexDirection: 'column', gap: 16 }}>
      <style>{PRINT_CSS}</style>

      {/* Header + buttons (not printed) */}
      <div className="no-print" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: 12, borderBottom: `1px solid ${C.line}`, paddingBottom: 14 }}>
        <div>
          <h2 style={{ margin: '0 0 8px', fontSize: 18, color: C.text }}>
            Supervisor Agent — Consolidated Research Report: {report.ticker} ({report.market})
          </h2>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
            <span style={{ ...badgeStyle(report.stance), textTransform: 'uppercase', fontSize: 12, padding: '3px 10px' }}>{report.stance}</span>
            <span style={{ ...box, padding: '3px 10px', fontSize: 12, fontFamily: 'monospace', color: C.soft }}>Composite Score: {report.composite_score}</span>
            {taskId && (
              <span style={{ backgroundColor: '#064e3b', border: '1px solid #065f46', color: C.green, padding: '3px 10px', borderRadius: 6, fontSize: 12 }}>
                DB Persisted: Task #{taskId}
              </span>
            )}
          </div>
        </div>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <button type="button" onClick={() => setShowTrace((s) => !s)} style={{ ...btn, color: C.cyan }}>
            {showTrace ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
            {showTrace ? 'Hide LangGraph Trace' : 'View LangGraph Trace'}
          </button>
          <button type="button" onClick={downloadMarkdown} style={btn}><Download size={14} /> Download .MD</button>
          <button type="button" onClick={() => window.print()} style={{ ...btn, backgroundColor: C.blue, color: '#fff', border: 'none' }}>
            <Printer size={14} /> Export PDF
          </button>
        </div>
      </div>

      {showTrace && trace.length > 0 && (
        <div className="no-print" style={{ backgroundColor: C.nav, border: `1px solid ${C.line}`, borderRadius: 8, padding: 14 }}>
          <div style={{ fontSize: 11, fontWeight: 700, color: C.cyan, letterSpacing: 0.6, marginBottom: 8 }}>LANGGRAPH SUPERVISOR STATE TRANSITIONS</div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6, fontFamily: 'monospace', fontSize: 12 }}>
            {trace.map((step, i) => (
              <div key={i} style={{ color: C.soft }}>
                <span style={{ color: C.dim }}>[{step.timestamp?.split('T')[1]?.slice(0, 8)}]</span>{' '}
                <span style={{ color: C.cyan, fontWeight: 700 }}>{step.node}</span> →{' '}
                <span style={{ color: step.action === 'ERROR' ? C.red : C.green }}>{step.action}</span>: {step.detail}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Everything inside this div is what "Export PDF" prints */}
      <div id="report-print" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
        <div>
          <h1 style={{ margin: '0 0 4px', fontSize: 20, color: C.text }}>Stock Research Report: {report.ticker} ({report.market})</h1>
          <div style={{ fontSize: 12, color: C.muted }}>
            Generated {new Date(report.generated_at).toLocaleString()} · Stance: <strong>{report.stance}</strong> · Composite score: <strong>{report.composite_score}</strong>
          </div>
        </div>

        <Section number={1} title="Supervisor Executive Summary" tag="ai">
          <p style={{ margin: '0 0 12px', fontSize: 13.5, color: C.soft, lineHeight: 1.65 }}>{ai.executive_summary}</p>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))', gap: 10 }}>
            {Object.entries(ai.agent_breakdown || {}).map(([name, val]) => (
              <div key={name} style={{ ...box, padding: 10 }}>
                <div style={{ fontSize: 11, textTransform: 'uppercase', color: C.muted }}>{name} agent</div>
                <div style={{ marginTop: 6 }}><span style={badgeStyle(val)}>{val}</span></div>
                <div style={{ fontSize: 11, color: C.dim, marginTop: 6 }}>status: {statuses[name] || 'unknown'}</div>
              </div>
            ))}
          </div>
        </Section>

        <Section number={2} title="Company Overview" tag="factual">
          <Table head={['Field', 'Value']} rows={overviewEntries(report.company_overview)} />
        </Section>

        <Section number={3} title="Fundamental Analysis" tag={['calculated', 'ai']}>
          <AgentLine agent={f} />
          <Table
            head={['Metric', 'Value', 'Source']}
            rows={Object.entries(f.metrics || {}).map(([k, v]) => [k, v, f.metric_sources?.[k] || 'N/A'])}
          />
          <div style={{ fontSize: 12, fontWeight: 600, color: C.soft, margin: '12px 0 6px' }}>
            Cross-check: calculated ratios vs provider-reported values
          </div>
          <Table
            head={['Metric', 'Calculated', 'Provider', 'Diff %', 'Agrees']}
            rows={(f.reconciliation || []).map((x) => [x.metric, x.calculated, x.provider, x.diff_pct, x.agrees ? 'yes' : 'NO'])}
          />
          <Bullets items={f.insights} />
        </Section>

        <Section number={4} title="Technical Analysis" tag={['calculated', 'ai']}>
          <AgentLine agent={t} />
          <Table head={['Indicator', 'Value']} rows={Object.entries(t.metrics || {})} />
          <Bullets items={t.insights} />
        </Section>

        <Section number={5} title="News & Sentiment Summary" tag={['factual', 'ai']}>
          <AgentLine agent={n} />
          {(n.articles || []).length === 0 ? (
            <div style={{ fontSize: 12.5, color: C.dim }}>No articles available.</div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {n.articles.map((a, i) => (
                <div key={i} style={{ borderBottom: `1px solid ${C.line}`, paddingBottom: 6, fontSize: 12.5 }}>
                  <a href={a.url} target="_blank" rel="noreferrer" style={{ color: C.blue, textDecoration: 'none', fontWeight: 600 }}>{a.title}</a>
                  <div style={{ color: C.muted, marginTop: 2 }}>
                    {a.source} · {a.date} · <span style={badgeStyle(a.sentiment)}>{a.sentiment}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
          <Bullets items={n.insights} />
        </Section>

        <Section number={6} title="Risk Assessment" tag={['calculated', 'ai']}>
          <AgentLine agent={r} />
          <Table head={['Risk metric', 'Value']} rows={Object.entries(r.metrics || {})} />
          <Bullets items={r.insights} />
        </Section>

        <Section number={7} title="Conflicting Findings Across Agents" tag="ai">
          {conflicts.length > 0 ? (
            <div style={{ color: C.amber }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12.5, fontWeight: 700 }}>
                <AlertTriangle size={14} /> {conflicts.length} conflict(s) detected
              </div>
              <Bullets items={conflicts} />
            </div>
          ) : (
            <div style={{ fontSize: 12.5, color: C.soft }}>No cross-agent conflicts detected.</div>
          )}
        </Section>

        <Section number={8} title="Factual Data Snapshot" tag="factual">
          <Table
            head={['Field', 'Value']}
            rows={[
              ['Latest close', fd.latest_close != null ? money(fd.latest_close) : 'N/A'],
              ['Latest volume', fd.latest_volume != null ? compactNum.format(fd.latest_volume) : 'N/A'],
              ['Analysis period', fd.analysis_period],
              ['Validated OHLCV rows', fd.ohlcv_rows_validated],
            ]}
          />
        </Section>

        <Section number={9} title="Calculated Composite Metrics" tag="calculated">
          <Table
            head={['Metric', 'Value']}
            rows={[
              ['Composite score', cm.composite_score],
              ['Fundamental score', cm.fundamental_score],
              ['Technical score', cm.technical_score],
            ]}
          />
        </Section>

        <Section number={10} title={`Source Citations & Retrieval Timestamps (${(fd.sources || []).length})`} tag="factual">
          <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            {(fd.sources || []).map((s, i) => (
              <div key={i} style={{ borderBottom: `1px solid ${C.line}`, paddingBottom: 6, fontSize: 12 }}>
                <a href={s.source_url} target="_blank" rel="noreferrer" style={{ color: C.blue, textDecoration: 'none', fontWeight: 600 }}>{s.title}</a>
                <div style={{ color: C.dim, marginTop: 2 }}>
                  Type: {s.source_type} · Published: {s.published_at || 'N/A'} · Retrieved: {new Date(s.retrieved_at).toLocaleString()}
                </div>
              </div>
            ))}
          </div>
        </Section>

        <Section number={11} title="Data Limitations & Disclaimers" tag="ai">
          <div style={{ color: C.amber }}><Bullets items={report.limitations} empty="None recorded." /></div>
        </Section>
      </div>
    </div>
  );
}