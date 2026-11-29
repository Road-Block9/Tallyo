import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import { Sidebar } from "./Sidebar";
import { Header } from "./Header";

/**
 * Standard Application Shell for Tallyo.
 * Composes the dark slate left sidebar, sticky header, and main content area.
 * Integrates directly with AuthContext for active user email, role, and logout.
 */
export function AppShell({
  children,
  pageTitle,
  overdueCount = 0,
}) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [isSidebarOpen, setIsSidebarOpen] = useState(false);

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col font-sans">
      {/* Sidebar Navigation */}
      <Sidebar
        role={user?.role || "member"}
        overdueCount={overdueCount}
        isOpen={isSidebarOpen}
        onClose={() => setIsSidebarOpen(false)}
      />

      {/* Main Layout Area */}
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
          {children}
        </main>
      </div>
    </div>
  );
}
