import React, { createContext, useContext, useState, useEffect, useCallback } from "react";
import { apiClient, ApiError, setUnauthorizedHandler } from "../api/client";

const AuthContext = createContext(null);

/**
 * Authentication Provider for Tallyo.
 * Treats the backend session cookie as the authoritative source of truth.
 * Never stores credentials or session tokens in localStorage or sessionStorage.
 */
export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [networkError, setNetworkError] = useState(null);

  // Restore authenticated session on application mount or refresh
  const restoreSession = useCallback(async () => {
    setIsLoading(true);
    setNetworkError(null);
    try {
      const data = await apiClient.getMe();
      if (data && data.user) {
        setUser(data.user);
      } else {
        setUser(null);
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        // Normal guest/unauthenticated state
        setUser(null);
      } else {
        // Network or server connectivity issue
        setNetworkError(err.message || "Failed to communicate with authentication server.");
        setUser(null);
      }
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    restoreSession();
  }, [restoreSession]);

  // Cleanly clear user state if a protected request encounters a 401 session expiration
  useEffect(() => {
    setUnauthorizedHandler(() => {
      setUser(null);
    });
    return () => {
      setUnauthorizedHandler(null);
    };
  }, []);

  /**
   * Log in user and establish session cookie with backend.
   */
  const login = async (email, password) => {
    setNetworkError(null);
    const data = await apiClient.login({ email, password });
    if (data && data.user) {
      setUser(data.user);
      return data.user;
    }
    throw new Error("Invalid response from login endpoint.");
  };

  /**
   * Register a new Member account.
   */
  const register = async (email, password) => {
    setNetworkError(null);
    return await apiClient.register({ email, password });
  };

  /**
   * Terminate active session and clear frontend state.
   */
  const logout = async () => {
    try {
      await apiClient.logout();
    } catch (err) {
      // Even if backend fails, clear client state to prevent zombie UI
      console.error("Logout request encountered error:", err);
    } finally {
      setUser(null);
      apiClient.clearCsrfToken();
    }
  };

  const value = {
    user,
    role: user?.role || null,
    isAuthenticated: !!user,
    isLoading,
    networkError,
    login,
    register,
    logout,
    refreshSession: restoreSession,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
}
