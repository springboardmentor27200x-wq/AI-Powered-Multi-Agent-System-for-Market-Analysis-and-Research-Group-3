import React, { useState } from 'react';
import { HelpCircle, ChevronDown, ChevronUp, BookOpen, Sparkles, AlertTriangle } from 'lucide-react';
import { EDUCATION_TOPICS } from '../../data/financialEducation';
import { useCopilotContext } from '../../context/CopilotContext';

/**
 * Accessible 3-Level Progressive Disclosure Component (Phase 5A.2 — Category C).
 * Consumes zero Gemini tokens unless user explicitly opens a drafted Copilot question.
 *
 * Level 1: Concise plain-English summary (always visible).
 * Level 2: Expandable "Why this matters" & practical interpretation.
 * Level 3: Implemented formula, methodological limitations & optional Copilot draft prompt.
 */
export function ProgressiveDisclosureCard({
  topicId = null,
  topic = null,
  guidance = null,
  title = null,
  level1 = null,
  level2 = null,
  level3 = null,
  limitations = null,
  copilotPrompt = null,
  hasFormula = true,
  defaultExpanded = false,
  compact = false,
}) {
  const [expanded, setExpanded] = useState(defaultExpanded);
  const { openCopilotWithPrompt } = useCopilotContext();

  const resolved = topic || guidance || (topicId ? EDUCATION_TOPICS[topicId] : null);
  const showFormulaHeader = resolved?.hasFormula !== undefined ? Boolean(resolved.hasFormula) : Boolean(hasFormula);
  const heading =
    title ||
    resolved?.title ||
    (resolved?.term ? `${resolved.term}${resolved.abbreviation ? ` (${resolved.abbreviation})` : ''}` : 'Guide');
  const l1Text = level1 || resolved?.level1PlainEnglish || resolved?.level1 || '';
  const l2Text = level2 || resolved?.level2WhyItMatters || resolved?.level2 || '';
  const l3Formula = level3 || resolved?.level3Formula || resolved?.level3 || '';
  const interpText = resolved?.interpretation || '';
  const limitText = limitations || resolved?.limitations || '';

  return (
    <div
      style={{
        backgroundColor: '#F8FAFC',
        border: '1px solid #DCE2E9',
        borderRadius: '6px',
        padding: expanded ? (compact ? '10px 12px' : '12px 14px') : '7px 12px',
        fontSize: '12.5px',
      }}
    >
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '10px' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flex: 1, minWidth: 0 }}>
          <BookOpen size={14} color="#285B9E" style={{ flexShrink: 0 }} />
          <div style={{ fontWeight: 600, color: '#182B42', fontSize: compact ? '11.5px' : '12px' }}>
            {heading}
          </div>
        </div>

        {(l1Text || l2Text || l3Formula || limitText) && (
          <button
            type="button"
            onClick={() => setExpanded((prev) => !prev)}
            aria-expanded={expanded}
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: '4px',
              padding: '3px 9px',
              minHeight: '26px',
              borderRadius: '4px',
              border: '1px solid #CBD5E1',
              backgroundColor: '#FFFFFF',
              color: '#285B9E',
              fontSize: '11px',
              fontWeight: 600,
              cursor: 'pointer',
              flexShrink: 0,
            }}
          >
            <span>{expanded ? 'Hide Guide' : 'Show Guide'}</span>
            {expanded ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
          </button>
        )}
      </div>

      {expanded && (
        <div
          style={{
            marginTop: '9px',
            paddingTop: '9px',
            borderTop: '1px solid #E2E8F0',
            display: 'flex',
            flexDirection: 'column',
            gap: '8px',
            fontSize: '12px',
          }}
        >
          {l1Text && (
            <p style={{ color: '#475569', margin: 0, lineHeight: 1.5, fontSize: compact ? '11.5px' : '12px' }}>
              {l1Text}
            </p>
          )}
          {l2Text && (
            <div>
              <strong style={{ color: '#182B42' }}>Why it matters: </strong>
              <span style={{ color: '#334155', lineHeight: 1.55 }}>{l2Text}</span>
            </div>
          )}

          {l3Formula && (
            <div style={{ backgroundColor: '#FFFFFF', border: '1px solid #E2E8F0', borderRadius: '4px', padding: '8px 10px' }}>
              <div style={{ fontSize: '10.5px', fontWeight: 700, color: '#64748B', textTransform: 'uppercase', marginBottom: '3px' }}>
                {showFormulaHeader ? 'Formula & Technical Detail' : 'How This Works in Practice'}
              </div>
              <div style={{ fontFamily: showFormulaHeader ? 'var(--font-family-mono)' : 'inherit', fontSize: '11.5px', color: '#172B45', marginBottom: interpText ? '4px' : 0, lineHeight: 1.5 }}>
                {l3Formula}
              </div>
              {interpText && <div style={{ color: '#475569', lineHeight: 1.45 }}>{interpText}</div>}
            </div>
          )}

          {limitText && (
            <div style={{ display: 'flex', alignItems: 'flex-start', gap: '6px', color: '#92400E', backgroundColor: '#FFFBEB', border: '1px solid #FDE68A', borderRadius: '4px', padding: '6px 9px', fontSize: '11.5px' }}>
              <AlertTriangle size={13} style={{ flexShrink: 0, marginTop: '2px' }} />
              <span><strong>Limitation:</strong> {limitText}</span>
            </div>
          )}

          {copilotPrompt && (
            <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
              <button
                type="button"
                onClick={() =>
                  openCopilotWithPrompt({
                    prompt: copilotPrompt,
                    metricLabel: heading,
                  })
                }
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '5px',
                  padding: '4px 10px',
                  borderRadius: '4px',
                  border: '1px solid #BFDBFE',
                  backgroundColor: '#EBF2FA',
                  color: '#1E467B',
                  fontSize: '11.5px',
                  fontWeight: 600,
                  cursor: 'pointer',
                }}
              >
                <Sparkles size={12} />
                <span>Ask Copilot in Simple English</span>
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

/**
 * Compact multi-term guide strip using expandable glossary pills.
 */
export function TopicExplorerStrip({ topicIds = [], heading = 'Key Terms Explained', defaultOpen = false }) {
  const [stripOpen, setStripOpen] = useState(defaultOpen);
  const [selectedId, setSelectedId] = useState(null);
  const topics = topicIds.map((id) => EDUCATION_TOPICS[id]).filter(Boolean);
  if (topics.length === 0) return null;
  const activeTopic = topics.find((t) => t.id === selectedId) || null;

  return (
    <div
      style={{
        backgroundColor: '#FFFFFF',
        border: '1px solid #DCE2E9',
        borderRadius: '6px',
        padding: stripOpen ? '10px 12px' : '7px 12px',
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '8px' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '11.5px', fontWeight: 600, color: '#182B42' }}>
          <HelpCircle size={13} color="#285B9E" />
          <span>{heading} ({topics.length})</span>
        </div>
        <button
          type="button"
          aria-expanded={stripOpen}
          onClick={() => setStripOpen((prev) => !prev)}
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: '4px',
            padding: '3px 9px',
            minHeight: '26px',
            borderRadius: '4px',
            border: '1px solid #CBD5E1',
            backgroundColor: '#F8FAFC',
            color: '#285B9E',
            fontSize: '11px',
            fontWeight: 600,
            cursor: 'pointer',
          }}
        >
          <span>{stripOpen ? 'Hide Terms' : 'Show Terms'}</span>
          {stripOpen ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
        </button>
      </div>

      {stripOpen && (
        <div style={{ marginTop: '8px', paddingTop: '8px', borderTop: '1px solid #E2E8F0' }}>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
            {topics.map((t) => {
              const isActive = selectedId === t.id;
              return (
                <button
                  key={t.id}
                  type="button"
                  aria-expanded={isActive}
                  onClick={() => setSelectedId((prev) => (prev === t.id ? null : t.id))}
                  style={{
                    padding: '4px 9px',
                    fontSize: '11.5px',
                    fontWeight: 600,
                    borderRadius: '999px',
                    border: `1px solid ${isActive ? '#285B9E' : '#CBD5E1'}`,
                    backgroundColor: isActive ? '#EBF2FA' : '#F8FAFC',
                    color: isActive ? '#1E467B' : '#334155',
                    cursor: 'pointer',
                  }}
                >
                  {t.abbreviation || t.term}
                </button>
              );
            })}
          </div>

          {activeTopic && (
            <div style={{ marginTop: '10px' }}>
              <ProgressiveDisclosureCard
                topic={activeTopic}
                defaultExpanded={true}
                compact={true}
                copilotPrompt={`What is ${activeTopic.term} and how does it apply here?`}
              />
            </div>
          )}
        </div>
      )}
    </div>
  );
}
