import { useState, useEffect, useCallback, useRef } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useStock } from '../context/StockContext';
import { useCopilotContext } from '../context/CopilotContext';
import { api } from '../services/api';

/**
 * Shared loader for agent views supporting both workspace live execution
 * and immutable historical snapshot inspection via ?result_id=<id>.
 */
export function useAgentSnapshotLoader(fetchLiveFn, defaultErrorMessage) {
  const { selectedStock, setSelectedStock } = useStock();
  const { syncPageContext } = useCopilotContext();
  const [searchParams, setSearchParams] = useSearchParams();
  const resultId = searchParams.get('result_id');

  const [loading, setLoading] = useState(false);
  const [isRerunning, setIsRerunning] = useState(false);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  const fetchLiveRef = useRef(fetchLiveFn);
  fetchLiveRef.current = fetchLiveFn;
  const skipNextAutoLoadRef = useRef(false);
  const prevStockIdRef = useRef(selectedStock?.id);
  const reqSeqRef = useRef(0);

  const loadLiveAnalysis = useCallback(
    async (stockId, forceRefresh = false) => {
      if (!stockId) return;
      const reqId = ++reqSeqRef.current;
      if (forceRefresh) {
        setIsRerunning(true);
      } else {
        setLoading(true);
      }
      setError(null);
      try {
        const res = await fetchLiveRef.current(stockId, forceRefresh);
        if (reqId === reqSeqRef.current) {
          setData(res);
        }
      } catch (err) {
        if (reqId === reqSeqRef.current) {
          setData(null);
          setError(err.message || defaultErrorMessage);
        }
      } finally {
        if (reqId === reqSeqRef.current) {
          setLoading(false);
          setIsRerunning(false);
        }
      }
    },
    [defaultErrorMessage]
  );

  const loadSnapshot = useCallback(async (snapshotId) => {
    const reqId = ++reqSeqRef.current;
    setLoading(true);
    setError(null);
    setData(null);
    try {
      const res = await api.getResearchResult(snapshotId);
      if (reqId === reqSeqRef.current) {
        setData(res);
      }
    } catch (err) {
      if (reqId === reqSeqRef.current) {
        setData(null);
        setError(err.message || 'Failed to load persisted historical research snapshot');
      }
    } finally {
      if (reqId === reqSeqRef.current) {
        setLoading(false);
        setIsRerunning(false);
      }
    }
  }, []);

  useEffect(() => {
    const prevStockId = prevStockIdRef.current;
    prevStockIdRef.current = selectedStock?.id;
    if (
      prevStockId &&
      selectedStock?.id &&
      prevStockId !== selectedStock.id &&
      resultId &&
      data?.stock?.id !== selectedStock.id
    ) {
      setData(null);
      setSearchParams({}, { replace: true });
      return;
    }
    if (resultId) {
      loadSnapshot(resultId);
      return;
    }
    if (skipNextAutoLoadRef.current) {
      skipNextAutoLoadRef.current = false;
      return;
    }
    setData(null);
    if (!selectedStock) return;
    loadLiveAnalysis(selectedStock.id, false);
  }, [resultId, selectedStock?.id, loadSnapshot, loadLiveAnalysis, setSearchParams]);

  const activeStock = data?.stock
    ? {
        id: data.stock.id,
        name: data.stock.company_name || data.stock.name || selectedStock?.name,
        ticker: data.stock.ticker || selectedStock?.ticker,
        exchange: data.stock.exchange || selectedStock?.exchange,
      }
    : selectedStock;

  useEffect(() => {
    const parsedRid = resultId && /^\d+$/.test(String(resultId)) ? Number(resultId) : null;
    syncPageContext({
      stockId: activeStock?.id ?? null,
      stockTicker: activeStock?.ticker ?? null,
      stockExchange: activeStock?.exchange ?? null,
      analysisPeriod: data?.analysis_period || '1y',
      resultId: parsedRid,
      workflowId: null,
      isHistorical: Boolean(parsedRid || data?.is_historical_snapshot),
    });
  }, [
    activeStock?.id,
    activeStock?.ticker,
    activeStock?.exchange,
    data?.analysis_period,
    data?.is_historical_snapshot,
    resultId,
    syncPageContext,
  ]);

  const runFreshAnalysis = useCallback(() => {
    const target = activeStock || selectedStock;
    if (!target?.id) return;
    if (resultId) {
      skipNextAutoLoadRef.current = true;
      if (target.id !== selectedStock?.id) {
        setSelectedStock(target);
      }
      setSearchParams({}, { replace: true });
    }
    loadLiveAnalysis(target.id, true);
  }, [activeStock, selectedStock, resultId, setSelectedStock, setSearchParams, loadLiveAnalysis]);

  return {
    selectedStock,
    activeStock,
    resultId,
    data,
    error,
    loading,
    isRerunning,
    runFreshAnalysis,
  };
}
