import { Navigate, Route, Routes } from 'react-router-dom'
import { AppShell } from './components/AppShell'
import { ProtectedRoute } from './components/ProtectedRoute'
import { Login } from './pages/Login'
import { Preferences } from './pages/Preferences'
import { Register } from './pages/Register'
import { Report } from './pages/Report'
import { Reports } from './pages/Reports'
import { Research } from './pages/Research'

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />
      <Route
        path="/preferences"
        element={
          <ProtectedRoute>
            <AppShell>
              <Preferences />
            </AppShell>
          </ProtectedRoute>
        }
      />
      <Route
        path="/research"
        element={
          <ProtectedRoute>
            <AppShell>
              <Research />
            </AppShell>
          </ProtectedRoute>
        }
      />
      <Route
        path="/research/:instrumentId"
        element={
          <ProtectedRoute>
            <AppShell>
              <Research />
            </AppShell>
          </ProtectedRoute>
        }
      />
      <Route
        path="/reports"
        element={
          <ProtectedRoute>
            <AppShell>
              <Reports />
            </AppShell>
          </ProtectedRoute>
        }
      />
      <Route
        path="/reports/:reportId"
        element={
          <ProtectedRoute>
            <AppShell>
              <Report />
            </AppShell>
          </ProtectedRoute>
        }
      />
      <Route path="*" element={<Navigate to="/research" replace />} />
    </Routes>
  )
}
