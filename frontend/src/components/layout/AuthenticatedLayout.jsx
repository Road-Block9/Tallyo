import React, { useState } from "react";
import { Outlet, useNavigate, useLocation } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import { useNotifications } from "../../context/NotificationContext";
import { Sidebar } from "./Sidebar";
import { Header } from "./Header";

/**
 * Shared Authenticated Layout for Tallyo.
 * Mounted as a parent route wrapping authenticated child routes (<Outlet />).
 * Prevents unmounting and remounting the sidebar/header shell during page transitions.
 */
export function AuthenticatedLayout() {
  const { user, logout } = useAuth();
  const { overdueCount } = useNotifications();
  const navigate = useNavigate();
  const location = useLocation();
  const [isSidebarOpen, setIsSidebarOpen] = useState(false);

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  // Derive contextual header title from current pathname
  const getContextualTitle = (pathname) => {
    if (pathname.startsWith("/dashboard")) return "Operational Dashboard";
    if (pathname.startsWith("/items")) return "Equipment Catalogue";
    if (pathname.startsWith("/loans")) return "Equipment Loans";
    if (pathname.startsWith("/custodians")) return "Custodian Management";
    if (pathname.startsWith("/alerts")) return "Overdue Alerts";
    if (pathname.startsWith("/my-loans")) return "My Borrowed Equipment";
    return "Tallyo Management";
  };

  const pageTitle = getContextualTitle(location.pathname);

  return (
    <div className="min-h-screen bg-[#F3F5FA] text-[#111827] flex flex-col font-sans">
      {/* Skip to Main Content Link for Keyboard / Screen Reader Navigation */}
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:px-3 focus:py-2 focus:bg-[#2457F5] focus:text-white focus:rounded-full focus:text-xs focus:font-semibold focus:shadow-md focus:outline-none focus:ring-2 focus:ring-white"
      >
        Skip to main content
      </a>

      {/* Mobile Off-Canvas Drawer */}
      <Sidebar
        role={user?.role || "member"}
        overdueCount={overdueCount}
        isOpen={isSidebarOpen}
        onClose={() => setIsSidebarOpen(false)}
      />

      {/* Full-Width Top-Nav Viewport Container (No Desktop Sidebar) */}
      <div className="flex flex-col flex-1 min-w-0">
        <Header
          title={pageTitle}
          userEmail={user?.email || "user@tallyo.dev"}
          userRole={user?.role || "member"}
          overdueCount={overdueCount}
          onOpenSidebar={() => setIsSidebarOpen(true)}
          onAlertClick={() => navigate("/alerts")}
          onLogout={handleLogout}
        />

        <main
          id="main-content"
          tabIndex="-1"
          className="flex-1 px-4 pb-8 pt-3 sm:px-6 lg:px-8 max-w-[1400px] w-full mx-auto space-y-6 outline-none"
        >
          <Outlet />
        </main>
      </div>
    </div>
  );
}
