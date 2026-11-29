import React from "react";
import { Menu, Bell, User as UserIcon, LogOut } from "lucide-react";

/**
 * Top contextual application Header for Tallyo.
 * Height: 56px (h-14), crisp bottom border, minimal elevation.
 * Displays contextual section title, role badge, authenticated email, and accessible sign-out control.
 */
export function Header({
  title,
  userEmail = "user@tallyo.dev",
  userRole = "member",
  overdueCount = 0,
  onOpenSidebar,
  onAlertClick,
  onLogout,
}) {
  return (
    <header className="sticky top-0 z-30 h-14 bg-white border-b border-slate-200 px-4 sm:px-6 flex items-center justify-between">
      <div className="flex items-center gap-3 min-w-0">
        {/* Mobile Hamburger Menu Toggle */}
        <button
          type="button"
          onClick={onOpenSidebar}
          className="lg:hidden p-2 min-h-[36px] min-w-[36px] flex items-center justify-center rounded-md text-slate-600 hover:text-slate-900 hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-900 cursor-pointer"
          aria-label="Open navigation menu"
          aria-controls="application-sidebar"
        >
          <Menu className="h-5 w-5" />
        </button>

        {/* Current View Title / Breadcrumb */}
        <div className="flex items-center gap-2 min-w-0">
          <span className="text-sm font-semibold text-slate-900 truncate">
            {title || "Overview"}
          </span>
        </div>
      </div>

      {/* Right Controls */}
      <div className="flex items-center gap-2 sm:gap-3 shrink-0">
        {/* Overdue Notification Bell (Librarian only) */}
        {userRole === "librarian" && (
          <button
            type="button"
            onClick={onAlertClick}
            className="relative p-2 min-h-[36px] min-w-[36px] flex items-center justify-center rounded-md text-slate-600 hover:text-slate-900 hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-900 transition-colors cursor-pointer"
            aria-label={overdueCount > 0 ? `Overdue alerts (${overdueCount} active)` : "Overdue alerts"}
            title="Overdue equipment queue"
          >
            <Bell className="h-4 w-4" />
            {overdueCount > 0 && (
              <span className="absolute top-1.5 right-1.5 h-2 w-2 rounded-full bg-red-600 ring-2 ring-white" />
            )}
          </button>
        )}

        {/* User Account Controls */}
        <div className="flex items-center gap-2 pl-2 border-l border-slate-200">
          <div
            className="h-7 w-7 rounded bg-slate-100 border border-slate-200 flex items-center justify-center text-slate-700 shrink-0"
            aria-hidden="true"
          >
            <UserIcon className="h-3.5 w-3.5" />
          </div>
          <div className="hidden sm:block text-left max-w-[200px]">
            <div className="text-xs font-semibold text-slate-800 leading-none truncate" title={userEmail}>
              {userEmail}
            </div>
            <div className="text-[10px] font-medium text-slate-500 capitalize leading-none mt-1">
              {userRole}
            </div>
          </div>

          {onLogout && (
            <button
              type="button"
              onClick={onLogout}
              className="ml-1 sm:ml-2 p-2 min-h-[36px] min-w-[36px] flex items-center justify-center rounded-md text-slate-500 hover:text-red-700 hover:bg-red-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-900 transition-colors cursor-pointer"
              title="Sign out of session"
              aria-label="Sign out of Tallyo"
            >
              <LogOut className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>
    </header>
  );
}
