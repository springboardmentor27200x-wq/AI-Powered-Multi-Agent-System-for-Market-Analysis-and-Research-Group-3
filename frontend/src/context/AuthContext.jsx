import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';
import { api } from '../services/api';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  const hydrateSession = useCallback(async () => {
    try {
      const me = await api.getMe();
      setUser(me);
    } catch (err) {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    hydrateSession();
  }, [hydrateSession]);

  const login = async (email, password) => {
    const res = await api.login(email, password);
    setUser(res.user);
    return res.user;
  };

  const register = async (payload) => {
    return await api.register(payload);
  };

  const updateProfile = async (payload) => {
    const updated = await api.updateProfile(payload);
    setUser(updated);
    return updated;
  };

  const logout = async () => {
    const currentUserId = user?.id;
    try {
      await api.logout();
    } catch (e) {
      // Proceed to clear client state even if session was already expired
    } finally {
      if (currentUserId) {
        try {
          localStorage.removeItem(`equitylens_active_stock_${currentUserId}`);
        } catch (e) {}
      }
      try {
        localStorage.removeItem('stock_analyst_active_stock');
      } catch (e) {}
      setUser(null);
    }
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        isAuthenticated: Boolean(user),
        isAdmin: (user?.role || '').toUpperCase() === 'ADMIN',
        login,
        register,
        logout,
        updateProfile,
        refreshUser: hydrateSession,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return ctx;
}
