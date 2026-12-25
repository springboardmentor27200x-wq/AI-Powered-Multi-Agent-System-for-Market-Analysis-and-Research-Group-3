import React, { createContext, useContext, useMemo, useState, useCallback, useEffect } from 'react';
import { useLocation, useSearchParams } from 'react-router-dom';
import { useStock } from './StockContext';

/**
 * Context exposing live workspace and page-local research state to EquityLens Copilot.
 *
 * Security boundary: All client-supplied context identifiers (stockId, exchange,
 * analysisPeriod, workflowId, resultId, isHistorical) are untrusted navigation hints.
 * The backend always re-resolves and verifies ownership against PostgreSQL.
 */
const CopilotContext = createContext({
  pageId: 'overview',
  stockId: null,
  stockTicker: null,
  stockExchange: null,
  comparisonStockId: null,
  comparisonTicker: null,
  analysisPeriod: '1y',
  workflowId: null,
  secondaryWorkflowId: null,
  resultId: null,
  metricId: null,
  documentId: null,
  isHistorical: false,
  pendingDraft: null,
  syncPageContext: () => {},
  clearPageContext: () => {},
  openCopilotWithPrompt: () => {},
  clearPendingDraft: () => {},
});

function resolvePageId(pathname) {
  if (!pathname) return 'overview';
  if (pathname.includes('/stock-explorer')) return 'stock_explorer';
  if (pathname.includes('/watchlist')) return 'watchlist';
  if (pathname.includes('/market-data')) return 'market_data';
  if (pathname.includes('/financial-documents')) return 'financial_documents';
  if (pathname.includes('/news')) return 'news_disclosures';
  if (pathname.includes('/compare-reports')) return 'compare_reports';
  if (pathname.includes('/compare-stocks')) return 'compare_stocks';
  if (pathname.includes('/comprehensive-research')) return 'comprehensive_research';
  if (pathname.includes('/research-history')) return 'research_history';
  if (pathname.includes('/agents/fundamental')) return 'fundamental_agent';
  if (pathname.includes('/agents/technical')) return 'technical_agent';
  if (pathname.includes('/agents/sentiment')) return 'sentiment_agent';
  if (pathname.includes('/agents/risk')) return 'risk_agent';
  if (pathname.includes('/profile')) return 'profile';
  return 'overview';
}

export function CopilotProvider({ children }) {
  const { selectedStock } = useStock();
  const location = useLocation();
  const [searchParams] = useSearchParams();
  const [pageOverrides, setPageOverrides] = useState({});
  const [pendingDraft, setPendingDraft] = useState(null);

  const pageId = resolvePageId(location.pathname);

  // Reset page-local overrides and transient contextual prompts automatically on route transitions
  useEffect(() => {
    setPageOverrides({});
    setPendingDraft(null);
  }, [location.pathname]);

  // Clear stale contextual metric/document overrides when active company changes
  useEffect(() => {
    setPageOverrides((prev) => {
      if (
        prev.metricId === undefined &&
        prev.documentId === undefined &&
        prev.secondaryWorkflowId === undefined &&
        prev.comparisonStockId === undefined
      ) {
        return prev;
      }
      const next = { ...prev };
      delete next.metricId;
      delete next.documentId;
      delete next.secondaryWorkflowId;
      delete next.comparisonStockId;
      delete next.comparisonTicker;
      return next;
    });
    setPendingDraft(null);
  }, [selectedStock?.id]);

  const syncPageContext = useCallback((nextCtx) => {
    if (!nextCtx || typeof nextCtx !== 'object') return;
    setPageOverrides((prev) => {
      const merged = { ...prev, ...nextCtx };
      const unchanged =
        prev.stockId === merged.stockId &&
        prev.stockTicker === merged.stockTicker &&
        prev.stockExchange === merged.stockExchange &&
        prev.comparisonStockId === merged.comparisonStockId &&
        prev.comparisonTicker === merged.comparisonTicker &&
        prev.analysisPeriod === merged.analysisPeriod &&
        prev.workflowId === merged.workflowId &&
        prev.secondaryWorkflowId === merged.secondaryWorkflowId &&
        prev.resultId === merged.resultId &&
        prev.metricId === merged.metricId &&
        prev.documentId === merged.documentId &&
        prev.isHistorical === merged.isHistorical;
      return unchanged ? prev : merged;
    });
  }, []);

  const clearPageContext = useCallback(() => {
    setPageOverrides({});
  }, []);

  const openCopilotWithPrompt = useCallback(({ prompt, metricLabel = null, contextOverrides = {} }) => {
    const cleanPrompt = String(prompt || '').trim();
    if (!cleanPrompt) return;
    if (contextOverrides && typeof contextOverrides === 'object' && Object.keys(contextOverrides).length > 0) {
      setPageOverrides((prev) => ({ ...prev, ...contextOverrides }));
    }
    setPendingDraft({
      id: `${Date.now()}-${Math.random().toString(16).slice(2)}`,
      prompt: cleanPrompt,
      metricLabel,
      contextOverrides: contextOverrides || {},
    });
  }, []);

  const clearPendingDraft = useCallback(() => {
    setPendingDraft(null);
  }, []);

  const value = useMemo(() => {
    const urlWorkflowId = searchParams.get('workflow_id') || null;
    const resultIdRaw = searchParams.get('result_id');
    const urlResultId = resultIdRaw && /^\d+$/.test(resultIdRaw) ? Number(resultIdRaw) : resultIdRaw || null;
    const urlPeriod = searchParams.get('period') || null;

    const workflowId = pageOverrides.workflowId !== undefined ? pageOverrides.workflowId : urlWorkflowId;
    const secondaryWorkflowId =
      pageOverrides.secondaryWorkflowId !== undefined ? pageOverrides.secondaryWorkflowId : null;
    const resultId = pageOverrides.resultId !== undefined ? pageOverrides.resultId : urlResultId;
    const metricId = pageOverrides.metricId !== undefined ? pageOverrides.metricId : null;
    const documentId = pageOverrides.documentId !== undefined ? pageOverrides.documentId : null;
    const analysisPeriod = pageOverrides.analysisPeriod || urlPeriod || '1y';
    const isHistorical =
      pageOverrides.isHistorical !== undefined
        ? Boolean(pageOverrides.isHistorical)
        : Boolean(workflowId || resultId || secondaryWorkflowId);

    const stockId =
      pageOverrides.stockId !== undefined
        ? pageOverrides.stockId
        : selectedStock?.id ?? null;
    const stockTicker = pageOverrides.stockTicker || selectedStock?.ticker || null;
    const stockExchange = pageOverrides.stockExchange || selectedStock?.exchange || null;
    const comparisonStockId =
      pageOverrides.comparisonStockId !== undefined ? pageOverrides.comparisonStockId : null;
    const comparisonTicker = pageOverrides.comparisonTicker || null;

    return {
      pageId,
      stockId,
      stockTicker,
      stockExchange,
      comparisonStockId,
      comparisonTicker,
      analysisPeriod,
      workflowId,
      secondaryWorkflowId,
      resultId,
      metricId,
      documentId,
      isHistorical,
      pendingDraft,
      syncPageContext,
      clearPageContext,
      openCopilotWithPrompt,
      clearPendingDraft,
    };
  }, [
    pageId,
    searchParams,
    selectedStock,
    pageOverrides,
    pendingDraft,
    syncPageContext,
    clearPageContext,
    openCopilotWithPrompt,
    clearPendingDraft,
  ]);

  return (
    <CopilotContext.Provider value={value}>
      {children}
    </CopilotContext.Provider>
  );
}

export function useCopilotContext() {
  return useContext(CopilotContext);
}
