import React from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate, useLocation } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import { StockProvider } from './context/StockContext';
import { CopilotProvider } from './context/CopilotContext';
import { ProtectedRoute, AdminRoute } from './components/auth/RouteGuards';
import { Shell } from './components/layout/Shell';
import { ErrorBoundary } from './components/common/ErrorBoundary';

// Public Pages
import { LandingPage } from './pages/public/LandingPage';
import { LoginPage } from './pages/public/LoginPage';
import { RegisterPage } from './pages/public/RegisterPage';
import { ForgotPasswordPage } from './pages/public/ForgotPasswordPage';
import { ResetPasswordPage } from './pages/public/ResetPasswordPage';
import { DemoPage } from './pages/public/DemoPage';
import { PrivacyPage } from './pages/public/PrivacyPage';
import { TermsPage } from './pages/public/TermsPage';

// Protected Research Workspace Pages
import { Overview } from './pages/Overview';
import { InvestmentExplorer } from './pages/InvestmentExplorer';
import { StockExplorer } from './pages/StockExplorer';
import { Watchlist } from './pages/Watchlist';
import { MarketData } from './pages/MarketData';
import { FinancialDocuments } from './pages/FinancialDocuments';
import { NewsDisclosures } from './pages/NewsDisclosures';
import { ResearchHistory } from './pages/ResearchHistory';
import { CompareReports } from './pages/CompareReports';
import { CompareStocks } from './pages/CompareStocks';
import { ComprehensiveResearch } from './pages/ComprehensiveResearch';
import { FundamentalAgent } from './pages/FundamentalAgent';
import { TechnicalAgent } from './pages/TechnicalAgent';
import { SentimentAgent } from './pages/SentimentAgent';
import { RiskAgent } from './pages/RiskAgent';
import { ProfilePage } from './pages/ProfilePage';

// Admin Console
import { AdminDashboard } from './pages/admin/AdminDashboard';

import './index.css';

function ProtectedWorkspace() {
  return (
    <ProtectedRoute>
      <StockProvider>
        <CopilotProvider>
          <Shell>
            <ErrorBoundary fallbackTitle="View Rendering Error">
              <Routes>
                <Route path="overview" element={<Overview />} />
                <Route path="investment-explorer" element={<InvestmentExplorer />} />
                <Route path="stock-explorer" element={<StockExplorer />} />
                <Route path="watchlist" element={<Watchlist />} />
                <Route path="market-data" element={<MarketData />} />
                <Route path="financial-documents" element={<FinancialDocuments />} />
                <Route path="news" element={<NewsDisclosures />} />
                <Route path="research-history" element={<ResearchHistory />} />
                <Route path="compare-reports" element={<CompareReports />} />
                <Route path="compare-stocks" element={<CompareStocks />} />
                <Route path="comprehensive-research" element={<ComprehensiveResearch />} />
                <Route path="agents/fundamental" element={<FundamentalAgent />} />
                <Route path="agents/technical" element={<TechnicalAgent />} />
                <Route path="agents/sentiment" element={<SentimentAgent />} />
                <Route path="agents/risk" element={<RiskAgent />} />
                <Route path="profile" element={<ProfilePage />} />
                <Route path="*" element={<Navigate to="/app/overview" replace />} />
              </Routes>
            </ErrorBoundary>
          </Shell>
        </CopilotProvider>
      </StockProvider>
    </ProtectedRoute>
  );
}

function QueryPreservingRedirect({ to }) {
  const location = useLocation();
  return <Navigate to={`${to}${location.search || ''}`} replace />;
}

export function App() {
  return (
    <Router>
      <AuthProvider>
        <ErrorBoundary fallbackTitle="Application Error">
          <Routes>
            {/* Public Marketing & Authentication Routes */}
            <Route path="/" element={<LandingPage />} />
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />
            <Route path="/forgot-password" element={<ForgotPasswordPage />} />
            <Route path="/reset-password" element={<ResetPasswordPage />} />
            <Route path="/demo" element={<DemoPage />} />
            <Route path="/privacy" element={<PrivacyPage />} />
            <Route path="/terms" element={<TermsPage />} />

            {/* Protected Research Workspace */}
            <Route path="/app/*" element={<ProtectedWorkspace />} />

            {/* Restricted Administration Workspace */}
            <Route
              path="/admin/*"
              element={
                <AdminRoute>
                  <Routes>
                    <Route path="overview" element={<AdminDashboard />} />
                    <Route path="agents" element={<AdminDashboard />} />
                    <Route path="copilot" element={<AdminDashboard />} />
                    <Route path="governance" element={<AdminDashboard />} />
                    <Route path="evaluation" element={<AdminDashboard />} />
                    <Route path="users" element={<AdminDashboard />} />
                    <Route path="database-health" element={<AdminDashboard />} />
                    <Route path="activity" element={<AdminDashboard />} />
                    <Route path="demo-requests" element={<AdminDashboard />} />
                    <Route path="*" element={<Navigate to="/admin/overview" replace />} />
                  </Routes>
                </AdminRoute>
              }
            />

            {/* Backwards-compatible redirects from legacy routes preserving query parameters */}
            <Route path="/explorer" element={<QueryPreservingRedirect to="/app/stock-explorer" />} />
            <Route path="/market-data" element={<QueryPreservingRedirect to="/app/market-data" />} />
            <Route path="/documents" element={<QueryPreservingRedirect to="/app/financial-documents" />} />
            <Route path="/news" element={<QueryPreservingRedirect to="/app/news" />} />
            <Route path="/research-history" element={<QueryPreservingRedirect to="/app/research-history" />} />
            <Route path="/comprehensive-research" element={<QueryPreservingRedirect to="/app/comprehensive-research" />} />
            <Route path="/agents/fundamental" element={<QueryPreservingRedirect to="/app/agents/fundamental" />} />
            <Route path="/agents/technical" element={<QueryPreservingRedirect to="/app/agents/technical" />} />
            <Route path="/agents/sentiment" element={<QueryPreservingRedirect to="/app/agents/sentiment" />} />
            <Route path="/agents/risk" element={<QueryPreservingRedirect to="/app/agents/risk" />} />
            <Route path="/history" element={<QueryPreservingRedirect to="/app/research-history" />} />
            <Route path="/sources" element={<QueryPreservingRedirect to="/admin/database-health" />} />

            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </ErrorBoundary>
      </AuthProvider>
    </Router>
  );
}

export default App;
