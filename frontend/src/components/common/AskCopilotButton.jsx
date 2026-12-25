import React from 'react';
import { Sparkles } from 'lucide-react';
import { useCopilotContext } from '../../context/CopilotContext';

/**
 * Compact, subtle Ask Copilot trigger that opens EquityLens Copilot and pre-populates
 * a reviewable, editable question without firing an automatic Gemini API call.
 */
export function AskCopilotButton({
  prompt,
  label = 'Ask Copilot',
  metricLabel = null,
  contextOverrides = {},
  compact = false,
  disabled = false,
  title = null,
}) {
  const { openCopilotWithPrompt } = useCopilotContext();

  const handleClick = (e) => {
    e.stopPropagation();
    if (disabled || !prompt) return;
    openCopilotWithPrompt({
      prompt,
      metricLabel: metricLabel || label,
      contextOverrides,
    });
  };

  return (
    <button
      type="button"
      onClick={handleClick}
      disabled={disabled}
      title={title || (disabled ? 'Unavailable for this item' : 'Open Copilot with this contextual question')}
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        gap: compact ? '3px' : '5px',
        padding: compact ? '2px 6px' : '4px 9px',
        fontSize: compact ? '10.5px' : '11.5px',
        fontWeight: 600,
        borderRadius: '4px',
        border: disabled ? '1px solid #E2E8F0' : '1px solid #CBD5E1',
        backgroundColor: disabled ? '#F8FAFC' : '#FFFFFF',
        color: disabled ? '#94A3B8' : '#285B9E',
        cursor: disabled ? 'not-allowed' : 'pointer',
        whiteSpace: 'normal',
        textAlign: 'left',
        maxWidth: '100%',
        transition: 'border-color 0.15s ease, background-color 0.15s ease',
      }}
      onMouseEnter={(e) => {
        if (!disabled) {
          e.currentTarget.style.borderColor = '#285B9E';
          e.currentTarget.style.backgroundColor = '#F0F5FA';
        }
      }}
      onMouseLeave={(e) => {
        if (!disabled) {
          e.currentTarget.style.borderColor = '#CBD5E1';
          e.currentTarget.style.backgroundColor = '#FFFFFF';
        }
      }}
    >
      <Sparkles size={compact ? 10 : 12} />
      <span>{label}</span>
    </button>
  );
}

export default AskCopilotButton;
