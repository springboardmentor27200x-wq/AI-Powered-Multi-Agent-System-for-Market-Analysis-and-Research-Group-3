import { useState, useEffect, useCallback } from 'react';
import { api } from '../services/api';

function makeStockKey(ticker, exchange = 'NSE') {
  return `${String(ticker || '').trim().toUpperCase()}::${String(exchange || 'NSE').trim().toUpperCase()}`;
}

export function useWatchlistState() {
  const [watchlistMap, setWatchlistMap] = useState({});
  const [busyKey, setBusyKey] = useState(null);
  const [watchlistError, setWatchlistError] = useState(null);

  const loadWatchlist = useCallback(async () => {
    try {
      const res = await api.getWatchlist();
      const map = {};
      for (const item of res?.items || []) {
        map[makeStockKey(item.ticker, item.exchange)] = item;
      }
      setWatchlistMap(map);
      setWatchlistError(null);
    } catch (err) {
      setWatchlistError(err?.message || 'Unable to sync watchlist state.');
    }
  }, []);

  useEffect(() => {
    loadWatchlist();
  }, [loadWatchlist]);

  const isWatchlisted = useCallback(
    (ticker, exchange = 'NSE') => Boolean(watchlistMap[makeStockKey(ticker, exchange)]),
    [watchlistMap]
  );

  const toggleWatchlist = useCallback(
    async ({ stockId = null, ticker, exchange = 'NSE', bseCode = null }) => {
      const key = makeStockKey(ticker, exchange);
      const existing = watchlistMap[key];
      setBusyKey(key);
      setWatchlistError(null);
      try {
        if (existing) {
          await api.removeFromWatchlist(existing.stock_id);
          setWatchlistMap((prev) => {
            const next = { ...prev };
            delete next[key];
            return next;
          });
          return false;
        }
        const res = await api.addToWatchlist({
          stockId,
          ticker,
          exchange,
          bseCode,
        });
        if (res?.item) {
          setWatchlistMap((prev) => ({
            ...prev,
            [makeStockKey(res.item.ticker, res.item.exchange)]: res.item,
          }));
        }
        return true;
      } catch (err) {
        setWatchlistError(err?.message || 'Watchlist action failed.');
        return null;
      } finally {
        setBusyKey(null);
      }
    },
    [watchlistMap]
  );

  return {
    isWatchlisted,
    isBusy: (ticker, exchange = 'NSE') => busyKey === makeStockKey(ticker, exchange),
    toggleWatchlist,
    watchlistError,
    refreshWatchlist: loadWatchlist,
  };
}
