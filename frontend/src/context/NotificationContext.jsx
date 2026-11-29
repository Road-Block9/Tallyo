import React, {
  createContext,
  useContext,
  useState,
  useEffect,
  useCallback,
  useRef,
} from "react";
import { useAuth } from "./AuthContext";
import { apiClient } from "../api/client";

const NotificationContext = createContext(null);

const POLLING_INTERVAL_MS = 60000; // 60 seconds

/**
 * Shared Notification Context managing live overdue alert counts for Librarians.
 * Follows Vercel React Best Practices & Technical Archive principles:
 * - Only active for authenticated Librarians; zero polling for Members
 * - Refreshes on window focus and visibility change
 * - 60s background interval without overlapping requests (inFlight guard)
 * - Automatic cleanup on unmount or user logout
 * - Exportable refreshOverdueCount for reactive lifecycle mutation sync
 */
export function NotificationProvider({ children }) {
  const { user } = useAuth();
  const isLibrarian = user?.role === "librarian";

  const [overdueCount, setOverdueCount] = useState(0);
  const inFlightRef = useRef(false);

  const fetchCount = useCallback(async () => {
    if (!isLibrarian) {
      setOverdueCount(0);
      return;
    }
    if (inFlightRef.current) return;

    inFlightRef.current = true;
    try {
      const data = await apiClient.getOverdueAlertsCount();
      if (typeof data?.count === "number") {
        setOverdueCount(data.count);
      }
    } catch (err) {
      // Quietly ignore polling failure to prevent disruptive UI crashes
      console.warn("Failed to fetch overdue alerts count:", err?.message || err);
    } finally {
      inFlightRef.current = false;
    }
  }, [isLibrarian]);

  // Initial fetch and focus / visibility event listeners
  useEffect(() => {
    if (!isLibrarian) {
      setOverdueCount(0);
      return;
    }

    // Immediate fetch on mount/auth
    fetchCount();

    // Refresh when window regains focus
    const handleFocus = () => {
      fetchCount();
    };

    // Refresh when tab becomes visible
    const handleVisibilityChange = () => {
      if (document.visibilityState === "visible") {
        fetchCount();
      }
    };

    window.addEventListener("focus", handleFocus);
    document.addEventListener("visibilitychange", handleVisibilityChange);

    // 60-second periodic polling interval
    const intervalId = setInterval(() => {
      if (document.visibilityState === "visible") {
        fetchCount();
      }
    }, POLLING_INTERVAL_MS);

    return () => {
      window.removeEventListener("focus", handleFocus);
      document.removeEventListener("visibilitychange", handleVisibilityChange);
      clearInterval(intervalId);
    };
  }, [isLibrarian, fetchCount]);

  const value = {
    overdueCount,
    refreshOverdueCount: fetchCount,
  };

  return (
    <NotificationContext.Provider value={value}>
      {children}
    </NotificationContext.Provider>
  );
}

export function useNotifications() {
  const context = useContext(NotificationContext);
  if (!context) {
    // Provide a safe fallback if used outside provider
    return {
      overdueCount: 0,
      refreshOverdueCount: async () => {},
    };
  }
  return context;
}
