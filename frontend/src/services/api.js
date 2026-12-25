const API_BASE = '/api/v1';

function getCookie(name) {
  if (typeof document === 'undefined') return null;
  const cookies = document.cookie ? document.cookie.split('; ') : [];
  for (const c of cookies) {
    const idx = c.indexOf('=');
    if (idx === -1) continue;
    const key = decodeURIComponent(c.slice(0, idx));
    if (key === name) {
      return decodeURIComponent(c.slice(idx + 1));
    }
  }
  return null;
}

async function fetchJSON(url, options = {}) {
  const method = (options.method || 'GET').toUpperCase();
  const isMutation = ['POST', 'PUT', 'PATCH', 'DELETE'].includes(method);
  const csrfToken = getCookie('equitylens_csrf');

  const headers = {
    'Content-Type': 'application/json',
    ...options.headers,
  };

  if (isMutation && csrfToken) {
    headers['X-CSRF-Token'] = csrfToken;
  }

  const res = await fetch(url, {
    credentials: 'include',
    ...options,
    method,
    headers,
  });

  if (!res.ok) {
    let errorMsg = `Request failed (${res.status})`;
    let errorCode = null;
    let correlationId = null;
    let retryAfterSeconds = null;
    const retryHdr = res.headers.get('Retry-After');
    if (retryHdr && /^\d+$/.test(retryHdr.trim())) {
      retryAfterSeconds = Number(retryHdr.trim());
    }
    try {
      const errData = await res.json();
      const detail = errData?.detail;
      if (typeof detail === 'string') {
        errorMsg = detail;
      } else if (Array.isArray(detail)) {
        errorMsg = detail.map((d) => d?.msg || 'Invalid input').join(' ');
      } else if (detail && typeof detail === 'object') {
        errorMsg = detail.message || errorMsg;
        errorCode = detail.error_code || null;
        correlationId = detail.correlation_id || null;
        if (detail.retry_after_seconds != null) {
          retryAfterSeconds = Number(detail.retry_after_seconds);
        }
      }
    } catch (e) {
      // Ignore non-JSON error responses
    }
    const err = new Error(errorMsg);
    err.status = res.status;
    err.errorCode = errorCode;
    err.correlationId = correlationId;
    err.retryAfter = retryAfterSeconds;
    throw err;
  }

  return await res.json();
}

export const api = {
  // Public Liveness & Access Policy
  getHealth: () => fetchJSON(`${API_BASE}/health`),

  getAccessPolicy: () => fetchJSON(`${API_BASE}/auth/access-policy`),

  // Authentication
  register: (payload) =>
    fetchJSON(`${API_BASE}/auth/register`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  login: (email, password) =>
    fetchJSON(`${API_BASE}/auth/login`, {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),

  logout: () =>
    fetchJSON(`${API_BASE}/auth/logout`, {
      method: 'POST',
    }),

  getMe: () => fetchJSON(`${API_BASE}/auth/me`),

  updateProfile: (payload) =>
    fetchJSON(`${API_BASE}/auth/me`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  forgotPassword: (email) =>
    fetchJSON(`${API_BASE}/auth/forgot-password`, {
      method: 'POST',
      body: JSON.stringify({ email }),
    }),

  resetPassword: (payload) =>
    fetchJSON(`${API_BASE}/auth/reset-password`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  changePassword: (payload) =>
    fetchJSON(`${API_BASE}/auth/change-password`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // Public Demo Request
  submitDemoRequest: (payload) =>
    fetchJSON(`${API_BASE}/demo-requests`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // Stocks (Authenticated Workspace)
  searchStocks: (query, exchange = null, recordHistory = true, searchActionId = null, signal = null) => {
    const params = new URLSearchParams({ q: query, record_history: String(recordHistory) });
    if (exchange && exchange !== 'ALL') params.append('exchange', exchange);
    if (searchActionId) params.append('search_action_id', searchActionId);
    return fetchJSON(`${API_BASE}/stocks/search?${params.toString()}`, signal ? { signal } : {});
  },

  selectStock: (ticker, exchange = 'NSE', bseCode = null, historyId = null, searchActionId = null, sourceSurface = null) => {
    const params = new URLSearchParams({ ticker, exchange });
    if (bseCode) params.append('bse_code', bseCode);
    if (historyId) params.append('history_id', String(historyId));
    if (searchActionId) params.append('search_action_id', String(searchActionId));
    if (sourceSurface) params.append('source_surface', String(sourceSurface));
    return fetchJSON(`${API_BASE}/stocks/select?${params.toString()}`, { method: 'POST' });
  },

  getStockById: (stockId) => fetchJSON(`${API_BASE}/stocks/${stockId}`),

  // Market Data
  getMarketData: (stockId, period = '1y', startDate = null, endDate = null) => {
    const params = new URLSearchParams({ period });
    if (startDate) params.append('start_date', startDate);
    if (endDate) params.append('end_date', endDate);
    return fetchJSON(`${API_BASE}/market-data/${stockId}?${params.toString()}`);
  },

  // Financial Documents
  getDocuments: (stockId, category = null) => {
    const params = new URLSearchParams();
    if (category && category !== 'ALL') params.append('category', category);
    const qs = params.toString() ? `?${params.toString()}` : '';
    return fetchJSON(`${API_BASE}/documents/${stockId}${qs}`);
  },

  // Financial News
  getNews: (stockId, sourceType = null, limit = 50, sourceCategory = null) => {
    const params = new URLSearchParams({ limit });
    if (sourceType && sourceType !== 'ALL') params.append('source_type', sourceType);
    if (sourceCategory && sourceCategory !== 'ALL') params.append('source_category', sourceCategory);
    return fetchJSON(`${API_BASE}/news/${stockId}?${params.toString()}`);
  },

  // Manual Refresh
  triggerRefresh: (stockId, options = {}) => {
    const body = {
      refresh_market_data: options.refreshMarketData ?? true,
      refresh_news: options.refreshNews ?? true,
      refresh_documents: options.refreshDocuments ?? false,
      historical_period: options.historicalPeriod ?? '1y',
    };
    return fetchJSON(`${API_BASE}/refresh/${stockId}`, {
      method: 'POST',
      body: JSON.stringify(body),
    });
  },

  // Research Agents APIs (User-Isolated)
  getFundamentalAnalysis: (stockId, forceRefresh = false) =>
    fetchJSON(`${API_BASE}/agents/fundamental/${stockId}?force_refresh=${forceRefresh}`),

  getTechnicalAnalysis: (stockId, forceRefresh = false) =>
    fetchJSON(`${API_BASE}/agents/technical/${stockId}?force_refresh=${forceRefresh}`),

  getNewsSentimentAnalysis: (stockId, forceRefresh = false) =>
    fetchJSON(`${API_BASE}/agents/news-sentiment/${stockId}?force_refresh=${forceRefresh}`),

  getRiskAnalysis: (stockId, forceRefresh = false) =>
    fetchJSON(`${API_BASE}/agents/risk/${stockId}?force_refresh=${forceRefresh}`),

  getResearchHistory: ({ stockId = null, limit = 20, offset = 0 } = {}) => {
    const params = new URLSearchParams({ limit, offset });
    if (stockId) params.append('stock_id', stockId);
    return fetchJSON(`${API_BASE}/agents/history?${params.toString()}`);
  },

  getResearchResult: (resultId) => fetchJSON(`${API_BASE}/agents/history/${resultId}`),

  // Comprehensive LangGraph Research Workflows (User-Isolated)
  resolveResearchWorkflow: ({ stockId, analysisPeriod = '1y', autoInitiate = true }) => {
    const params = new URLSearchParams({
      stock_id: String(stockId),
      analysis_period: analysisPeriod,
      auto_initiate: String(Boolean(autoInitiate)),
    });
    return fetchJSON(`${API_BASE}/research/workflows/resolve?${params.toString()}`);
  },

  startResearchWorkflow: ({ stockId, analysisPeriod = '1y', forceRefresh = false, autoResolve = false, idempotencyKey = null }) =>
    fetchJSON(`${API_BASE}/research/workflows`, {
      method: 'POST',
      body: JSON.stringify({
        stock_id: stockId,
        analysis_period: analysisPeriod,
        force_refresh: forceRefresh,
        auto_resolve: autoResolve,
        idempotency_key: idempotencyKey,
      }),
    }),

  getResearchWorkflow: (workflowId) =>
    fetchJSON(`${API_BASE}/research/workflows/${encodeURIComponent(workflowId)}`),

  listResearchWorkflows: ({ stockId = null, limit = 20, offset = 0 } = {}) => {
    const params = new URLSearchParams({ limit, offset });
    if (stockId) params.append('stock_id', stockId);
    return fetchJSON(`${API_BASE}/research/workflows?${params.toString()}`);
  },

  compareResearchWorkflows: (previousWorkflowId, nextWorkflowId) => {
    const params = new URLSearchParams({
      previous_workflow_id: previousWorkflowId,
      next_workflow_id: nextWorkflowId,
    });
    return fetchJSON(`${API_BASE}/research/workflows/compare?${params.toString()}`);
  },

  downloadResearchWorkflowPdf: async (workflowId, fallbackFilename = null) => {
    const res = await fetch(`${API_BASE}/research/workflows/${encodeURIComponent(workflowId)}/download`, {
      method: 'GET',
      credentials: 'include',
    });
    if (!res.ok) {
      let msg = `Download failed (${res.status})`;
      try {
        const body = await res.json();
        if (body?.detail) msg = body.detail;
      } catch {
        // Keep status error message
      }
      throw new Error(msg);
    }
    const cd = res.headers.get('Content-Disposition') || '';
    const match = cd.match(/filename="?([^";\n]+)"?/i);
    const filename = (match && match[1]) || fallbackFilename || `EquityLens_Report_${workflowId}.pdf`;
    const blob = await res.blob();
    const url = window.URL.createObjectURL(blob);
    try {
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
    } finally {
      window.URL.revokeObjectURL(url);
    }
    return filename;
  },

  // Admin Monitoring & Management APIs (Admin Role Required)
  getAdminOverview: () => fetchJSON(`${API_BASE}/admin/overview`),

  getAdminUsers: ({ limit = 20, offset = 0 } = {}) => {
    const params = new URLSearchParams({ limit, offset });
    return fetchJSON(`${API_BASE}/admin/users?${params.toString()}`);
  },

  getAdminLoginHistory: ({ limit = 25, offset = 0, statusFilter = null } = {}) => {
    const params = new URLSearchParams({ limit, offset });
    if (statusFilter && statusFilter !== 'ALL') params.append('status_filter', statusFilter);
    return fetchJSON(`${API_BASE}/admin/login-history?${params.toString()}`);
  },

  getAdminSearchHistory: ({ limit = 25, offset = 0 } = {}) => {
    const params = new URLSearchParams({ limit, offset });
    return fetchJSON(`${API_BASE}/admin/search-history?${params.toString()}`);
  },

  getAdminDemoRequests: ({ limit = 25, offset = 0, statusFilter = null } = {}) => {
    const params = new URLSearchParams({ limit, offset });
    if (statusFilter && statusFilter !== 'ALL') params.append('status_filter', statusFilter);
    return fetchJSON(`${API_BASE}/admin/demo-requests?${params.toString()}`);
  },

  updateAdminDemoStatus: (requestId, status) =>
    fetchJSON(`${API_BASE}/admin/demo-requests/${requestId}`, {
      method: 'PATCH',
      body: JSON.stringify({ status }),
    }),

  getAdminDataSources: () => fetchJSON(`${API_BASE}/admin/data-sources`),

  getAdminWorkflows: ({ limit = 25, offset = 0, statusFilter = null } = {}) => {
    const params = new URLSearchParams({ limit, offset });
    if (statusFilter && statusFilter !== 'ALL') params.append('status_filter', statusFilter);
    return fetchJSON(`${API_BASE}/admin/workflows?${params.toString()}`);
  },

  getAdminAnalyticsOverview: (window = 'all') =>
    fetchJSON(`${API_BASE}/admin/analytics/overview?window=${encodeURIComponent(window)}`),

  getAdminAnalyticsAgents: (window = 'all') =>
    fetchJSON(`${API_BASE}/admin/analytics/agents?window=${encodeURIComponent(window)}`),

  getAdminAnalyticsCopilot: (window = 'all') =>
    fetchJSON(`${API_BASE}/admin/analytics/copilot?window=${encodeURIComponent(window)}`),

  getAdminAnalyticsGovernance: (window = 'all') =>
    fetchJSON(`${API_BASE}/admin/analytics/governance?window=${encodeURIComponent(window)}`),

  getAdminAnalyticsEvaluation: () =>
    fetchJSON(`${API_BASE}/admin/analytics/evaluation`),

  // Personal Watchlist (Authenticated User-Scoped)
  getWatchlist: () => fetchJSON(`${API_BASE}/watchlist`),

  addToWatchlist: ({ stockId = null, ticker = null, exchange = 'NSE', bseCode = null } = {}) =>
    fetchJSON(`${API_BASE}/watchlist`, {
      method: 'POST',
      body: JSON.stringify({
        ...(stockId ? { stock_id: stockId } : {}),
        ...(ticker ? { ticker, exchange, ...(bseCode ? { bse_code: bseCode } : {}) } : {}),
      }),
    }),

  removeFromWatchlist: (stockId) =>
    fetchJSON(`${API_BASE}/watchlist/${stockId}`, {
      method: 'DELETE',
    }),

  // EquityLens Context-Aware Research Copilot (Authenticated User-Scoped)
  listAssistantConversations: () => fetchJSON(`${API_BASE}/assistant/conversations`),

  createAssistantConversation: ({ title = null, context = null } = {}) =>
    fetchJSON(`${API_BASE}/assistant/conversations`, {
      method: 'POST',
      body: JSON.stringify({ title, context }),
    }),

  getAssistantConversation: (conversationUid) =>
    fetchJSON(`${API_BASE}/assistant/conversations/${encodeURIComponent(conversationUid)}`),

  sendAssistantMessage: (conversationUid, { message, context = null, idempotencyKey = null, allowExternalRefresh = false }) =>
    fetchJSON(`${API_BASE}/assistant/conversations/${encodeURIComponent(conversationUid)}/messages`, {
      method: 'POST',
      body: JSON.stringify({
        message,
        context,
        idempotency_key: idempotencyKey,
        allow_external_refresh: allowExternalRefresh,
      }),
    }),

  deleteAssistantConversation: (conversationUid) =>
    fetchJSON(`${API_BASE}/assistant/conversations/${encodeURIComponent(conversationUid)}`, {
      method: 'DELETE',
    }),

  // Market & Comparative Intelligence (Phase 3C)
  getMarketOverview: ({
    indexSymbol = 'NIFTY50',
    period = '3mo',
    mostSearchedWindow = '30d',
    refresh = false,
  } = {}) => {
    const params = new URLSearchParams({
      index_symbol: indexSymbol,
      period,
      most_searched_window: mostSearchedWindow,
      refresh: String(Boolean(refresh)),
    });
    return fetchJSON(`${API_BASE}/market-intelligence/overview?${params.toString()}`);
  },

  getIndexTrend: ({ indexSymbol = 'NIFTY50', period = '3mo', refresh = false } = {}) => {
    const params = new URLSearchParams({
      index_symbol: indexSymbol,
      period,
      refresh: String(Boolean(refresh)),
    });
    return fetchJSON(`${API_BASE}/market-intelligence/index-trend?${params.toString()}`);
  },

  getRecentCompanies: () => fetchJSON(`${API_BASE}/market-intelligence/recent-companies`),

  compareStocks: ({ stockAId, stockBId, period = '1y', includeBenchmark = true }) => {
    const params = new URLSearchParams({
      stock_a_id: String(stockAId),
      stock_b_id: String(stockBId),
      period,
      include_benchmark: String(Boolean(includeBenchmark)),
    });
    return fetchJSON(`${API_BASE}/market-intelligence/compare-stocks?${params.toString()}`);
  },
};
