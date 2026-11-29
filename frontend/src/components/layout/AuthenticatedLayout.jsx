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
    <div className="min-h-screen bg-slate-50 flex flex-col font-sans">
      {/* Persistent Sidebar Navigation */}
      <Sidebar
        role={user?.role || "member"}
        overdueCount={overdueCount}
        isOpen={isSidebarOpen}
        onClose={() => setIsSidebarOpen(false)}
      />

      {/* Main Viewport Container */}
      <div className="lg:pl-60 flex flex-col flex-1 min-w-0">
        <Header
          title={pageTitle}
          userEmail={user?.email || "user@tallyo.dev"}
          userRole={user?.role || "member"}
          overdueCount={overdueCount}
          onOpenSidebar={() => setIsSidebarOpen(true)}
          onAlertClick={() => navigate("/alerts")}
          onLogout={handleLogout}
        />

        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-7xl w-full mx-auto space-y-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
