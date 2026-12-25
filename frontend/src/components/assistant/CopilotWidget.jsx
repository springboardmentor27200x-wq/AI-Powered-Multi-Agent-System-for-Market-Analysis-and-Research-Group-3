import React, { useState, useEffect, useRef, useCallback } from 'react';
import {
  Sparkles,
  X,
  Maximize2,
  Minimize2,
  Minus,
  Plus,
  History,
  Send,
  Copy,
  Check,
  Trash2,
  RefreshCw,
  ExternalLink,
  AlertCircle,
  MessageSquare,
  ShieldCheck
} from 'lucide-react';
import { useCopilotContext } from '../../context/CopilotContext';
import { api } from '../../services/api';

function buildSuggestedQuestions(ctx) {
  const ticker = ctx.stockTicker;
  const page = ctx.pageId;
  if (!ticker) {
    return [
      'How do I explore covered NSE/BSE companies?',
      'How does Personal Stock Watchlist work?',
      'What is Wilder\'s RSI 14?',
    ];
  }
  if (page === 'technical_agent' || page === 'market_data') {
    return [
      `What is ${ticker}'s RSI(14) over the ${ctx.analysisPeriod} window?`,
      `Explain MACD and SMA signals for ${ticker}.`,
      `Compare ${ticker} with TCS using stored research.`,
    ];
  }
  if (page === 'fundamental_agent') {
    return [
      `Explain ${ticker}'s profitability and leverage ratios.`,
      `Why did ${ticker} receive its fundamental verdict?`,
      `Compare ${ticker} against TCS using stored data.`,
    ];
  }
  if (page === 'risk_agent') {
    return [
      `Why was ${ticker}'s risk classification assigned?`,
      `Explain ${ticker}'s 95% daily VaR and max drawdown simply.`,
      'Summarize the comprehensive report.',
    ];
  }
  if (page === 'news_disclosures' || page === 'sentiment_agent') {
    return [
      `Show recent verified company news for ${ticker}.`,
      `Explain ${ticker}'s news sentiment classification.`,
      `How does recent news interact with ${ticker}'s risk level?`,
    ];
  }
  return [
    `Why was ${ticker}'s risk classification assigned?`,
    `Summarize ${ticker}'s comprehensive research report.`,
    `Show recent company news for ${ticker}.`,
  ];
}

function makeKey() {
  if (typeof crypto !== 'undefined' && crypto.randomUUID) {
    return crypto.randomUUID();
  }
  return `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function isSafeHttpUrl(url) {
  return typeof url === 'string' && (url.startsWith('https://') || url.startsWith('http://'));
}

export function CopilotWidget() {
  const copilotCtx = useCopilotContext();
  const [isOpen, setIsOpen] = useState(false);
  const [isExpanded, setIsExpanded] = useState(false);
  const [showHistory, setShowHistory] = useState(false);

  const [conversations, setConversations] = useState([]);
  const [activeConvUid, setActiveConvUid] = useState(null);
  const [activeTitle, setActiveTitle] = useState('New Research Conversation');
  const [messages, setMessages] = useState([]);

  const [inputText, setInputText] = useState('');
  const [isLoadingConv, setIsLoadingConv] = useState(false);
  const [isSending, setIsSending] = useState(false);
  const [errorMsg, setErrorMsg] = useState(null);
  const [lastFailedPayload, setLastFailedPayload] = useState(null);
  const [copiedId, setCopiedId] = useState(null);
  const [confirmDeleteUid, setConfirmDeleteUid] = useState(null);
  const [contextNotice, setContextNotice] = useState(null);
  const [activePromptBadge, setActivePromptBadge] = useState(null);

  const inputRef = useRef(null);
  const messagesEndRef = useRef(null);
  const sendEpochRef = useRef(0);
  const prevContextKeyRef = useRef(null);
  const lastDraftIdRef = useRef(null);

  const buildPayloadContext = useCallback(
    () => ({
      page_id: copilotCtx.pageId,
      stock_id: copilotCtx.stockId,
      comparison_stock_id: copilotCtx.comparisonStockId,
      exchange: copilotCtx.stockExchange,
      analysis_period: copilotCtx.analysisPeriod,
      workflow_id: copilotCtx.workflowId,
      secondary_workflow_id: copilotCtx.secondaryWorkflowId,
      result_id: copilotCtx.resultId,
      metric_id: copilotCtx.metricId,
      document_id: copilotCtx.documentId,
      is_historical: copilotCtx.isHistorical,
    }),
    [copilotCtx]
  );

  // Pre-fill editable contextual prompt from integrated Ask Copilot actions without auto-calling Gemini
  useEffect(() => {
    const draft = copilotCtx.pendingDraft;
    if (!draft || draft.id === lastDraftIdRef.current) return;
    lastDraftIdRef.current = draft.id;
    setIsOpen(true);
    setShowHistory(false);
    setErrorMsg(null);
    setInputText(draft.prompt || '');
    setActivePromptBadge(draft.metricLabel || null);
    copilotCtx.clearPendingDraft();
    setTimeout(() => {
      inputRef.current?.focus();
    }, 80);
  }, [copilotCtx]);

  // Detect company or snapshot switches while a conversation has messages
  const prevStockIdRef = useRef(copilotCtx.stockId);
  useEffect(() => {
    if (prevStockIdRef.current && copilotCtx.stockId && prevStockIdRef.current !== copilotCtx.stockId) {
      sendEpochRef.current += 1;
      setIsSending(false);
    }
    prevStockIdRef.current = copilotCtx.stockId;

    const key = `${copilotCtx.stockId || 'none'}::${copilotCtx.workflowId || ''}::${copilotCtx.resultId || ''}::${copilotCtx.analysisPeriod}`;
    if (prevContextKeyRef.current && prevContextKeyRef.current !== key && messages.length > 0) {
      const label = copilotCtx.stockTicker
        ? `${copilotCtx.stockTicker} (${copilotCtx.analysisPeriod}${copilotCtx.isHistorical ? ', Historical' : ''})`
        : 'Workspace Overview';
      setContextNotice(`Workspace context updated to ${label}. New questions will use this authoritative context.`);
    } else {
      setContextNotice(null);
    }
    prevContextKeyRef.current = key;
  }, [copilotCtx.stockId, copilotCtx.stockTicker, copilotCtx.workflowId, copilotCtx.resultId, copilotCtx.analysisPeriod, copilotCtx.isHistorical, messages.length]);

  const loadConversationsList = useCallback(async () => {
    try {
      const list = await api.listAssistantConversations();
      setConversations(Array.isArray(list) ? list : []);
    } catch {
      // Non-fatal while closed
    }
  }, []);

  useEffect(() => {
    if (isOpen) {
      loadConversationsList();
      setTimeout(() => {
        inputRef.current?.focus();
      }, 60);
    }
  }, [isOpen, loadConversationsList]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isSending]);

  useEffect(() => {
    const handleKey = (e) => {
      if (e.key === 'Escape' && isOpen) {
        setIsOpen(false);
      }
    };
    window.addEventListener('keydown', handleKey);
    return () => window.removeEventListener('keydown', handleKey);
  }, [isOpen]);

  const handleNewConversation = async () => {
    setErrorMsg(null);
    setLastFailedPayload(null);
    setContextNotice(null);
    setConfirmDeleteUid(null);
    setShowHistory(false);
    sendEpochRef.current += 1;
    setActiveConvUid(null);
    setActiveTitle('New Research Conversation');
    setMessages([]);
    setTimeout(() => inputRef.current?.focus(), 40);
  };

  const handleSelectConversation = async (uid) => {
    setIsLoadingConv(true);
    setErrorMsg(null);
    setConfirmDeleteUid(null);
    const epoch = ++sendEpochRef.current;
    try {
      const detail = await api.getAssistantConversation(uid);
      if (epoch !== sendEpochRef.current) return;
      setActiveConvUid(detail.conversation_uid);
      setActiveTitle(detail.title || 'Research Conversation');
      setMessages(Array.isArray(detail.messages) ? detail.messages : []);
      setShowHistory(false);
    } catch (err) {
      if (epoch === sendEpochRef.current) {
        setErrorMsg(err?.message || 'Unable to load conversation history.');
      }
    } finally {
      if (epoch === sendEpochRef.current) {
        setIsLoadingConv(false);
      }
    }
  };

  const handleDeleteConversation = async (uid) => {
    try {
      await api.deleteAssistantConversation(uid);
      setConversations((prev) => prev.filter((c) => c.conversation_uid !== uid));
      setConfirmDeleteUid(null);
      if (activeConvUid === uid) {
        handleNewConversation();
      }
    } catch (err) {
      setErrorMsg(err?.message || 'Failed to delete conversation.');
    }
  };

  const sendQuery = async (rawText, allowExternalRefresh = false, retryIdemKey = null) => {
    const trimmed = String(rawText || '').trim();
    if (!trimmed || isSending) return;

    const ctxSnapshot = buildPayloadContext();
    const idemKey = retryIdemKey || makeKey();
    const epoch = sendEpochRef.current;

    setIsSending(true);
    setErrorMsg(null);
    setLastFailedPayload(null);

    let convUid = activeConvUid;
    try {
      if (!convUid) {
        const created = await api.createAssistantConversation({
          title: null,
          context: ctxSnapshot,
        });
        if (epoch !== sendEpochRef.current) return;
        convUid = created.conversation_uid;
        setActiveConvUid(convUid);
      }

      // Optimistic user bubble
      const tempUserId = `temp-user-${idemKey}`;
      setMessages((prev) => [
        ...prev.filter((m) => m.id !== tempUserId),
        {
          id: tempUserId,
          role: 'USER',
          content: trimmed,
          created_at: new Date().toISOString(),
          status: 'COMPLETED',
        },
      ]);
      if (!retryIdemKey) setInputText('');

      const result = await api.sendAssistantMessage(convUid, {
        message: trimmed,
        context: ctxSnapshot,
        idempotencyKey: idemKey,
        allowExternalRefresh,
      });
      if (epoch !== sendEpochRef.current) return;

      const resp = result.response || {};
      if (result.conversation_title) setActiveTitle(result.conversation_title);

      setMessages((prev) => {
        const withoutTemp = prev.filter((m) => m.id !== tempUserId && m.id !== result.assistant_message_id);
        return [
          ...withoutTemp,
          {
            id: result.user_message_id || tempUserId,
            role: 'USER',
            content: trimmed,
            context_snapshot: resp.authoritative_context,
            status: 'COMPLETED',
            created_at: new Date().toISOString(),
          },
          {
            id: result.assistant_message_id || `resp-${idemKey}`,
            role: 'ASSISTANT',
            content: resp.answer_text || '',
            resolved_intent: resp.resolved_intent,
            context_snapshot: resp.authoritative_context,
            evidence_references: resp.evidence_references || [],
            execution_metadata: {
              model_name: resp.model_name,
              ai_available: resp.ai_available,
              execution_duration_ms: resp.execution_duration_ms,
              tools_executed: resp.tools_executed,
              source_timestamps: resp.source_timestamps,
              limitations: resp.limitations,
              suggested_followups: resp.suggested_followups,
              token_usage: resp.token_usage,
              fallback_used: resp.fallback_used,
              error_category: resp.error_category,
            },
            status: resp.execution_status || 'COMPLETED',
            created_at: new Date().toISOString(),
          },
        ];
      });
      loadConversationsList();
    } catch (err) {
      if (epoch !== sendEpochRef.current) return;
      setErrorMsg(err?.message || 'Copilot request failed.');
      setLastFailedPayload({ message: trimmed, allowExternalRefresh, idempotencyKey: idemKey });
    } finally {
      if (epoch === sendEpochRef.current) {
        setIsSending(false);
      }
    }
  };

  const handleCopy = async (id, text) => {
    try {
      await navigator.clipboard.writeText(text || '');
      setCopiedId(id);
      setTimeout(() => setCopiedId((prev) => (prev === id ? null : prev)), 1500);
    } catch {
      // Clipboard API fallback ignored cleanly
    }
  };

  const suggestions = buildSuggestedQuestions(copilotCtx);

  if (!isOpen) {
    const tooltipLabel = copilotCtx.stockTicker
      ? `Ask EquityLens Copilot (${copilotCtx.stockTicker})`
      : 'Ask EquityLens Research Copilot';
    return (
      <button
        type="button"
        onClick={() => setIsOpen(true)}
        aria-label="Open EquityLens Research Copilot"
        title={tooltipLabel}
        style={{
          position: 'fixed',
          bottom: '20px',
          right: '20px',
          zIndex: 950,
          width: '58px',
          height: '58px',
          borderRadius: '16px',
          display: 'inline-flex',
          alignItems: 'center',
          justifyContent: 'center',
          backgroundColor: '#172B45',
          color: '#FFFFFF',
          border: '1px solid rgba(255,255,255,0.22)',
          boxShadow: '0 10px 26px rgba(15, 23, 42, 0.28)',
          cursor: 'pointer',
          padding: 0,
        }}
      >
        <Sparkles size={22} color="#93C5FD" />
        {copilotCtx.stockTicker && (
          <span
            aria-hidden="true"
            style={{
              position: 'absolute',
              top: '-5px',
              right: '-4px',
              backgroundColor: '#2563EB',
              color: '#FFFFFF',
              padding: '1px 5px',
              borderRadius: '999px',
              fontSize: '9px',
              fontWeight: 700,
              lineHeight: 1.3,
              border: '1.5px solid #FFFFFF',
              maxWidth: '52px',
              overflow: 'hidden',
              textOverflow: 'ellipsis',
              whiteSpace: 'nowrap',
            }}
          >
            {copilotCtx.stockTicker}
          </span>
        )}
      </button>
    );
  }

  const panelWidth = isExpanded ? 'min(640px, calc(100vw - 24px))' : 'min(420px, calc(100vw - 24px))';
  const panelHeight = isExpanded ? 'min(82vh, 720px)' : 'min(72vh, 590px)';

  return (
    <section
      aria-label="EquityLens Context-Aware Research Copilot"
      style={{
        position: 'fixed',
        bottom: '18px',
        right: '18px',
        width: panelWidth,
        height: panelHeight,
        zIndex: 960,
        backgroundColor: '#FFFFFF',
        border: '1px solid var(--color-border)',
        borderRadius: '10px',
        boxShadow: '0 16px 42px rgba(15, 23, 42, 0.24)',
        display: 'flex',
        flexDirection: 'column',
        overflow: 'hidden',
      }}
    >
      {/* Top Bar */}
      <div
        style={{
          backgroundColor: '#172B45',
          color: '#FFFFFF',
          padding: '10px 14px',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: '8px',
          flexShrink: 0,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px', minWidth: 0 }}>
          <Sparkles size={16} color="#93C5FD" />
          <div style={{ minWidth: 0 }}>
            <div style={{ fontSize: '13px', fontWeight: 700, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
              EquityLens Copilot
            </div>
            <div style={{ fontSize: '10.5px', color: '#CBD5E1', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
              {activeTitle}
            </div>
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '4px', flexShrink: 0 }}>
          <button
            type="button"
            onClick={() => setShowHistory((v) => !v)}
            title="Conversation History"
            aria-label="Toggle Conversation History"
            style={{
              background: showHistory ? 'rgba(255,255,255,0.2)' : 'rgba(255,255,255,0.08)',
              border: 'none',
              color: '#FFFFFF',
              borderRadius: '4px',
              padding: '5px 7px',
              cursor: 'pointer',
              display: 'inline-flex',
              alignItems: 'center',
              gap: '4px',
              fontSize: '11px',
            }}
          >
            <History size={13} />
          </button>
          <button
            type="button"
            onClick={handleNewConversation}
            title="New Conversation"
            aria-label="Start New Conversation"
            style={{
              background: 'rgba(255,255,255,0.08)',
              border: 'none',
              color: '#FFFFFF',
              borderRadius: '4px',
              padding: '5px 7px',
              cursor: 'pointer',
              display: 'inline-flex',
              alignItems: 'center',
              gap: '3px',
              fontSize: '11px',
            }}
          >
            <Plus size={13} />
          </button>
          <button
            type="button"
            onClick={() => setIsExpanded((v) => !v)}
            title={isExpanded ? 'Restore Compact Size' : 'Expand Panel'}
            aria-label={isExpanded ? 'Restore Compact Size' : 'Expand Panel'}
            style={{
              background: 'rgba(255,255,255,0.08)',
              border: 'none',
              color: '#FFFFFF',
              borderRadius: '4px',
              padding: '5px 7px',
              cursor: 'pointer',
            }}
          >
            {isExpanded ? <Minimize2 size={13} /> : <Maximize2 size={13} />}
          </button>
          <button
            type="button"
            onClick={() => setIsOpen(false)}
            title="Minimize Copilot"
            aria-label="Minimize Copilot"
            style={{
              background: 'rgba(255,255,255,0.08)',
              border: 'none',
              color: '#FFFFFF',
              borderRadius: '4px',
              padding: '5px 7px',
              cursor: 'pointer',
            }}
          >
            <Minus size={13} />
          </button>
        </div>
      </div>

      {/* Authoritative Context Strip */}
      <div
        style={{
          padding: '7px 12px',
          backgroundColor: '#F8FAFC',
          borderBottom: '1px solid var(--color-border-subtle)',
          fontSize: '11px',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          flexWrap: 'wrap',
          gap: '6px',
          flexShrink: 0,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
          <span className="badge badge-primary" style={{ fontSize: '10px' }}>
            {copilotCtx.stockTicker
              ? copilotCtx.comparisonTicker
                ? `${copilotCtx.stockTicker} vs ${copilotCtx.comparisonTicker}`
                : `${copilotCtx.stockTicker} (${copilotCtx.stockExchange || 'NSE'})`
              : 'No Stock Active'}
          </span>
          <span className="badge badge-neutral" style={{ fontSize: '10px' }}>
            {copilotCtx.pageId.replace(/_/g, ' ')}
          </span>
          <span className="badge badge-neutral" style={{ fontSize: '10px' }}>
            Period: {copilotCtx.analysisPeriod}
          </span>
          {copilotCtx.isHistorical && (
            <span className="badge badge-warning" style={{ fontSize: '10px' }}>
              {copilotCtx.secondaryWorkflowId
                ? `Comparing ${copilotCtx.secondaryWorkflowId} -> ${copilotCtx.workflowId}`
                : `Historical Snapshot ${copilotCtx.workflowId || `#${copilotCtx.resultId}`}`}
            </span>
          )}
          {activePromptBadge && (
            <span className="badge badge-primary" style={{ fontSize: '10px', backgroundColor: '#EFF6FF', color: '#1D4ED8' }}>
              Focus: {activePromptBadge}
            </span>
          )}
        </div>
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: '3px', color: 'var(--color-text-secondary)', fontSize: '10px' }}>
          <ShieldCheck size={11} color="#21865B" /> Evidence-Grounded
        </span>
      </div>

      {contextNotice && (
        <div
          style={{
            padding: '6px 12px',
            backgroundColor: '#EFF6FF',
            borderBottom: '1px solid #BFDBFE',
            fontSize: '11px',
            color: '#1E40AF',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            gap: '8px',
          }}
        >
          <span>{contextNotice}</span>
          <button
            type="button"
            onClick={() => setContextNotice(null)}
            style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#1E40AF' }}
            aria-label="Dismiss context notice"
          >
            <X size={12} />
          </button>
        </div>
      )}

      {/* Body: Either Conversation History Drawer or Active Chat Thread */}
      {showHistory ? (
        <div style={{ flex: 1, overflowY: 'auto', padding: '12px', backgroundColor: '#F5F7FA' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '10px' }}>
            <strong style={{ fontSize: '12.5px', color: 'var(--color-text-primary)' }}>
              Saved Conversations ({conversations.length})
            </strong>
            <button type="button" onClick={() => setShowHistory(false)} className="btn btn-secondary" style={{ fontSize: '11px', padding: '3px 8px' }}>
              Back to Chat
            </button>
          </div>
          {conversations.length === 0 ? (
            <div style={{ padding: '20px', textAlign: 'center', fontSize: '12px', color: 'var(--color-text-secondary)' }}>
              No saved conversations yet. Start asking questions to persist research threads automatically.
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
              {conversations.map((c) => (
                <div
                  key={c.conversation_uid}
                  style={{
                    backgroundColor: '#FFFFFF',
                    border: c.conversation_uid === activeConvUid ? '1px solid var(--color-primary)' : '1px solid var(--color-border)',
                    borderRadius: '6px',
                    padding: '9px 11px',
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '8px' }}>
                    <button
                      type="button"
                      onClick={() => handleSelectConversation(c.conversation_uid)}
                      style={{
                        background: 'none',
                        border: 'none',
                        padding: 0,
                        textAlign: 'left',
                        cursor: 'pointer',
                        flex: 1,
                      }}
                    >
                      <div style={{ fontSize: '12.5px', fontWeight: 600, color: 'var(--color-text-primary)' }}>
                        {c.title}
                      </div>
                      <div style={{ fontSize: '10.5px', color: 'var(--color-text-secondary)', marginTop: '2px' }}>
                        {c.message_count} messages • {new Date(c.updated_at).toLocaleString('en-IN', { dateStyle: 'short', timeStyle: 'short' })}
                      </div>
                    </button>

                    {confirmDeleteUid === c.conversation_uid ? (
                      <div style={{ display: 'flex', gap: '4px' }}>
                        <button
                          type="button"
                          onClick={() => handleDeleteConversation(c.conversation_uid)}
                          className="btn"
                          style={{ fontSize: '10.5px', padding: '3px 7px', backgroundColor: '#C43D3D', color: '#FFFFFF' }}
                        >
                          Delete
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmDeleteUid(null)}
                          className="btn btn-secondary"
                          style={{ fontSize: '10.5px', padding: '3px 7px' }}
                        >
                          Cancel
                        </button>
                      </div>
                    ) : (
                      <button
                        type="button"
                        onClick={() => setConfirmDeleteUid(c.conversation_uid)}
                        title="Delete conversation"
                        aria-label={`Delete conversation ${c.title}`}
                        style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'var(--color-text-secondary)', padding: '3px' }}
                      >
                        <Trash2 size={13} />
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      ) : (
        <div style={{ flex: 1, overflowY: 'auto', padding: '12px', backgroundColor: '#F5F7FA', display: 'flex', flexDirection: 'column', gap: '10px' }}>
          {isLoadingConv && (
            <div style={{ fontSize: '12px', color: 'var(--color-text-secondary)', textAlign: 'center', padding: '12px' }}>
              Loading conversation history...
            </div>
          )}

          {!isLoadingConv && messages.length === 0 && (
            <div style={{ backgroundColor: '#FFFFFF', border: '1px solid var(--color-border-subtle)', borderRadius: '6px', padding: '12px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '12.5px', fontWeight: 700, color: 'var(--color-text-primary)', marginBottom: '6px' }}>
                <MessageSquare size={14} color="#285B9E" />
                <span>Ask EquityLens Copilot</span>
              </div>
              <p style={{ fontSize: '12px', color: 'var(--color-text-secondary)', lineHeight: 1.5, margin: '0 0 10px' }}>
                Ask evidence-grounded questions about your active security, financial metrics, technical indicators, risk classifications, saved snapshots, or recent verified news.
              </p>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
                {suggestions.map((q) => (
                  <button
                    key={q}
                    type="button"
                    onClick={() => sendQuery(q)}
                    style={{
                      textAlign: 'left',
                      padding: '7px 10px',
                      fontSize: '11.5px',
                      backgroundColor: '#F8FAFC',
                      border: '1px solid var(--color-border)',
                      borderRadius: '5px',
                      color: '#285B9E',
                      fontWeight: 500,
                      cursor: 'pointer',
                    }}
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((m) => {
            const isUser = m.role === 'USER';
            const meta = m.execution_metadata || {};
            const evRefs = Array.isArray(m.evidence_references) ? m.evidence_references : [];
            const lims = Array.isArray(meta.limitations) ? meta.limitations : [];
            const followups = Array.isArray(meta.suggested_followups) ? meta.suggested_followups : [];

            return (
              <div
                key={m.id}
                style={{
                  display: 'flex',
                  flexDirection: 'column',
                  alignItems: isUser ? 'flex-end' : 'flex-start',
                }}
              >
                <div
                  style={{
                    maxWidth: '92%',
                    padding: '9px 12px',
                    borderRadius: '8px',
                    backgroundColor: isUser ? '#285B9E' : '#FFFFFF',
                    color: isUser ? '#FFFFFF' : 'var(--color-text-primary)',
                    border: isUser ? 'none' : '1px solid var(--color-border)',
                    fontSize: '12.5px',
                    lineHeight: 1.5,
                    whiteSpace: 'pre-wrap',
                    wordBreak: 'break-word',
                  }}
                >
                  {m.content}

                  {!isUser && (
                    <div style={{ marginTop: '8px', paddingTop: '6px', borderTop: '1px solid #EEF2F6', fontSize: '10.5px', color: 'var(--color-text-secondary)' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '6px' }}>
                        <span>
                          {m.resolved_intent ? m.resolved_intent.replace(/_/g, ' ') : 'RESPONSE'}
                          {' • '}
                          {meta.ai_available ? (meta.model_name || 'Gemini') : 'Deterministic Evidence Mode'}
                          {meta.execution_duration_ms != null ? ` • ${meta.execution_duration_ms} ms` : ''}
                        </span>
                        <button
                          type="button"
                          onClick={() => handleCopy(m.id, m.content)}
                          title="Copy answer"
                          style={{
                            background: 'none',
                            border: 'none',
                            padding: '2px 4px',
                            cursor: 'pointer',
                            color: '#285B9E',
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '3px',
                            fontSize: '10.5px',
                          }}
                        >
                          {copiedId === m.id ? <Check size={11} /> : <Copy size={11} />}
                          {copiedId === m.id ? 'Copied' : 'Copy'}
                        </button>
                      </div>

                      {evRefs.length > 0 && (
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px', marginTop: '5px' }}>
                          {evRefs.slice(0, 4).map((er) =>
                            isSafeHttpUrl(er.url) ? (
                              <a
                                key={er.evidence_id}
                                href={er.url}
                                target="_blank"
                                rel="noopener noreferrer"
                                style={{
                                  fontSize: '10px',
                                  padding: '2px 6px',
                                  borderRadius: '4px',
                                  backgroundColor: '#F1F5F9',
                                  color: '#285B9E',
                                  textDecoration: 'none',
                                  display: 'inline-flex',
                                  alignItems: 'center',
                                  gap: '3px',
                                }}
                              >
                                {er.label.slice(0, 42)} <ExternalLink size={9} />
                              </a>
                            ) : (
                              <span
                                key={er.evidence_id}
                                style={{
                                  fontSize: '10px',
                                  padding: '2px 6px',
                                  borderRadius: '4px',
                                  backgroundColor: '#F1F5F9',
                                  color: '#475569',
                                }}
                              >
                                {er.evidence_id}
                              </span>
                            )
                          )}
                        </div>
                      )}

                      {lims.length > 0 && (
                        <div style={{ marginTop: '4px', color: '#64748B', fontSize: '10px' }}>
                          Note: {lims[0]}
                        </div>
                      )}

                      {followups.length > 0 && (
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px', marginTop: '6px' }}>
                          {followups.slice(0, 2).map((fq) => (
                            <button
                              key={fq}
                              type="button"
                              disabled={isSending}
                              onClick={() => sendQuery(fq)}
                              style={{
                                fontSize: '10.5px',
                                padding: '3px 7px',
                                borderRadius: '999px',
                                border: '1px solid #CBD5E1',
                                backgroundColor: '#F8FAFC',
                                color: '#172B45',
                                cursor: 'pointer',
                              }}
                            >
                              {fq}
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              </div>
            );
          })}

          {isSending && (
            <div style={{ fontSize: '12px', color: 'var(--color-text-secondary)', padding: '6px 10px', backgroundColor: '#FFFFFF', borderRadius: '6px', border: '1px solid var(--color-border-subtle)' }}>
              Retrieving authorized research evidence and synthesizing response...
            </div>
          )}

          {errorMsg && (
            <div
              role="alert"
              style={{
                padding: '9px 11px',
                backgroundColor: '#FEF2F2',
                border: '1px solid #FECACA',
                borderRadius: '6px',
                fontSize: '12px',
                color: '#991B1B',
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                gap: '8px',
              }}
            >
              <span style={{ display: 'inline-flex', alignItems: 'center', gap: '5px' }}>
                <AlertCircle size={14} /> {errorMsg}
              </span>
              {lastFailedPayload && (
                <button
                  type="button"
                  onClick={() =>
                    sendQuery(
                      lastFailedPayload.message,
                      lastFailedPayload.allowExternalRefresh,
                      lastFailedPayload.idempotencyKey
                    )
                  }
                  className="btn btn-secondary"
                  style={{ fontSize: '11px', padding: '3px 8px' }}
                >
                  <RefreshCw size={11} /> Retry
                </button>
              )}
            </div>
          )}
          <div ref={messagesEndRef} />
        </div>
      )}

      {/* Composer */}
      {!showHistory && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            sendQuery(inputText);
          }}
          style={{
            padding: '10px 12px',
            borderTop: '1px solid var(--color-border)',
            backgroundColor: '#FFFFFF',
            display: 'flex',
            gap: '8px',
            alignItems: 'center',
            flexShrink: 0,
          }}
        >
          <input
            ref={inputRef}
            type="text"
            value={inputText}
            onChange={(e) => setInputText(e.target.value)}
            maxLength={1500}
            placeholder={
              copilotCtx.stockTicker
                ? `Ask about ${copilotCtx.stockTicker} (${copilotCtx.analysisPeriod})...`
                : 'Ask a financial research or workspace question...'
            }
            aria-label="Message EquityLens Copilot"
            style={{
              flex: 1,
              padding: '8px 10px',
              fontSize: '12.5px',
              border: '1px solid var(--color-border)',
              borderRadius: '5px',
              backgroundColor: '#FFFFFF',
            }}
          />
          <button
            type="submit"
            disabled={isSending || !inputText.trim()}
            className="btn btn-primary"
            aria-label="Send message to Copilot"
            style={{ padding: '8px 12px' }}
          >
            <Send size={14} />
          </button>
        </form>
      )}
    </section>
  );
}
