import React, { createContext, useContext, useState, useEffect, useRef } from 'react';
import { api } from '../services/api';
import { useAuth } from './AuthContext';

const StockContext = createContext(null);

export function StockProvider({ children }) {
  const { user, refreshUser } = useAuth();
  const [selectedStock, setSelectedStock] = useState(null);
  const [isSelectingStock, setIsSelectingStock] = useState(false);
  const [selectionError, setSelectionError] = useState(null);
  const [selectionWarning, setSelectionWarning] = useState(null);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [refreshMessage, setRefreshMessage] = useState(null);
  const selectSeqRef = useRef(0);
  const lastSelectArgsRef = useRef(null);

  // Sync selectedStock exclusively from the authenticated user's saved selection or user-scoped storage.
  useEffect(() => {
    if (!user?.id) {
      setSelectedStock(null);
      setSelectionError(null);
      setSelectionWarning(null);
      return;
    }

    if (user.last_selected_stock) {
      setSelectedStock((prev) => {
        if (prev?.id === user.last_selected_stock.id) return prev;
        return user.last_selected_stock;
      });
      try {
        localStorage.setItem(
          `equitylens_active_stock_${user.id}`,
          JSON.stringify(user.last_selected_stock)
        );
      } catch (e) {}
      return;
    }

    try {
      const saved = localStorage.getItem(`equitylens_active_stock_${user.id}`);
      if (saved) {
        const parsed = JSON.parse(saved);
        setSelectedStock((prev) => (prev?.id === parsed?.id ? prev : parsed));
        return;
      }
    } catch (e) {}

    setSelectedStock(null);
  }, [user?.id, user?.last_selected_stock?.id]);

  const updateActiveStock = (stock) => {
    setSelectedStock(stock);
    if (!user?.id) return;
    try {
      if (stock) {
        localStorage.setItem(`equitylens_active_stock_${user.id}`, JSON.stringify(stock));
      } else {
        localStorage.removeItem(`equitylens_active_stock_${user.id}`);
      }
    } catch (e) {}
  };

  const clearSelectionError = () => setSelectionError(null);
  const clearSelectionWarning = () => setSelectionWarning(null);

  const handleSelectStock = async (
    ticker,
    exchange = 'NSE',
    bseCode = null,
    historyId = null,
    searchActionId = null,
    sourceSurface = null
  ) => {
    const seq = ++selectSeqRef.current;
    lastSelectArgsRef.current = { ticker, exchange, bseCode, historyId, searchActionId, sourceSurface };
    setIsSelectingStock(true);
    setSelectionError(null);
    setSelectionWarning(null);
    try {
      const stock = await api.selectStock(ticker, exchange, bseCode, historyId, searchActionId, sourceSurface);
      if (seq !== selectSeqRef.current) {
        return stock;
      }
      updateActiveStock(stock);
      if (Array.isArray(stock?.selection_warnings) && stock.selection_warnings.length > 0) {
        setSelectionWarning({
          ticker: stock.ticker,
          message: stock.selection_warnings[0],
        });
      }
      try {
        await refreshUser();
      } catch (refreshErr) {
        if (refreshErr?.status === 401) {
          setSelectionError({
            type: 'auth',
            ticker,
            message: 'Your session expired while switching companies. Please sign in again.',
          });
        }
      }
      return stock;
    } catch (err) {
      if (seq === selectSeqRef.current) {
        const isAuth = err?.status === 401;
        setSelectionError({
          type: isAuth ? 'auth' : 'selection',
          ticker,
          message: isAuth
            ? 'Your session has expired. Please sign in again to continue.'
            : (err?.message || `Could not switch active company to ${ticker}. Previous workspace preserved.`),
          canRetry: !isAuth,
        });
      }
      throw err;
    } finally {
      if (seq === selectSeqRef.current) {
        setIsSelectingStock(false);
      }
    }
  };

  const retryLastSelection = async () => {
    const args = lastSelectArgsRef.current;
    if (!args) return null;
    return await handleSelectStock(
      args.ticker,
      args.exchange,
      args.bseCode,
      args.historyId,
      args.searchActionId,
      args.sourceSurface
    );
  };

  const handleRefreshData = async (options = {}) => {
    if (!selectedStock) return;
    setIsRefreshing(true);
    setRefreshMessage('Updating market data, corporate filings, and news...');
    try {
      const res = await api.triggerRefresh(selectedStock.id, options);
      setRefreshMessage(
        `Update completed: ${res.records_ingested} new records added, ${res.records_skipped} existing records verified.`
      );
      setTimeout(() => setRefreshMessage(null), 5000);
      return res;
    } catch (err) {
      setRefreshMessage(err?.message || 'Unable to refresh market data right now.');
      setTimeout(() => setRefreshMessage(null), 6000);
      throw err;
    } finally {
      setIsRefreshing(false);
    }
  };

  return (
    <StockContext.Provider
      value={{
        selectedStock,
        isSelectingStock,
        selectionError,
        selectionWarning,
        clearSelectionError,
        clearSelectionWarning,
        retryLastSelection,
        setSelectedStock: updateActiveStock,
        selectStock: handleSelectStock,
        isRefreshing,
        refreshMessage,
        refreshData: handleRefreshData,
      }}
    >
      {children}
    </StockContext.Provider>
  );
}

export function useStock() {
  const context = useContext(StockContext);
  if (!context) {
    throw new Error('useStock must be used within a StockProvider');
  }
  return context;
}
