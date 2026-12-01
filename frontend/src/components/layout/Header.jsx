import React from "react";
import { Link, useLocation } from "react-router-dom";
import { Menu, Bell, LogOut } from "lucide-react";

/**
 * Top Horizontal Navigation Header for Tallyo (Colorful UI Redesign).
 * Matches the reference specification:
 * - Left: Vivid Royal Blue (#2457F5) circular Tallyo emblem + wordmark
 * - Center: Floating pill-shaped navigation bar with dark charcoal active pill (#1A1D23)
 * - Right: Overdue alert bell (Librarian) + dark charcoal user profile pill + sign-out button
 */
export function Header({
  userEmail = "user@tallyo.dev",
  userRole = "member",
  overdueCount = 0,
  onOpenSidebar,
  onAlertClick,
  onLogout,
}) {
  const location = useLocation();

  const librarianLinks = [
    { path: "/dashboard", label: "Dashboard" },
    { path: "/items", label: "Equipment" },
    { path: "/loans", label: "Loans" },
    { path: "/custodians", label: "Custodians" },
    {
      path: "/alerts",
      label: "Overdue Alerts",
      badge: overdueCount > 0 ? overdueCount : null,
    },
  ];

  const memberLinks = [
    { path: "/items", label: "Equipment" },
    { path: "/my-loans", label: "My Loans" },
  ];

  const links = userRole === "member" ? memberLinks : librarianLinks;
  const userInitial = (userEmail || "U").charAt(0).toUpperCase();
  const displayName = userEmail.includes("@") ? userEmail.split("@")[0] : userEmail;

  return (
    <header className="sticky top-0 z-30 bg-[#F3F5FA]/95 backdrop-blur-md px-4 sm:px-6 lg:px-8 pt-4 pb-2">
      <div className="max-w-[1400px] mx-auto bg-white/95 border border-[#ECEEF4] rounded-full px-3 sm:px-4 h-16 flex items-center justify-between gap-3 shadow-[0_2px_12px_rgba(17,24,39,0.03)]">
        {/* Left: Mobile Menu + Royal Blue Brand Emblem */}
        <div className="flex items-center gap-2.5 shrink-0">
          <button
            type="button"
            onClick={onOpenSidebar}
            className="lg:hidden p-2 min-h-[38px] min-w-[38px] flex items-center justify-center rounded-full bg-[#F3F5FA] text-[#111827] hover:bg-[#E7EBF5] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2457F5] cursor-pointer"
            aria-label="Open navigation menu"
            aria-controls="application-sidebar"
          >
            <Menu className="h-5 w-5" />
          </button>

          <Link
            to={userRole === "librarian" ? "/dashboard" : "/items"}
            className="flex items-center gap-2.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2457F5] rounded-lg pr-2"
            title="Tallyo"
          >
            <img
              src="/tallyo-logo.png"
              alt="Tallyo logo"
              className="h-9 w-9 object-contain shrink-0"
            />
            <span className="text-lg font-bold tracking-tight text-[#111827] hidden sm:inline">
              Tallyo
            </span>
          </Link>
        </div>

        {/* Center: Floating Pill Navigation (Desktop) */}
        <nav
          className="hidden lg:flex items-center gap-1 bg-[#F4F5F9] p-1.5 rounded-full border border-[#ECEEF4]"
          aria-label="Primary Navigation"
        >
          {links.map((link) => {
            const isActive =
              location.pathname === link.path ||
              (link.path !== "/" && location.pathname.startsWith(`${link.path}/`));

            return (
              <Link
                key={link.path}
                to={link.path}
                aria-current={isActive ? "page" : undefined}
                className={`inline-flex items-center gap-1.5 px-4 py-2 text-sm rounded-full transition-all duration-150 select-none whitespace-nowrap ${
                  isActive
                    ? "bg-[#1A1D23] text-white font-semibold shadow-sm"
                    : "text-[#5A6072] hover:text-[#111827] hover:bg-white/80 font-medium"
                } focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2457F5]`}
              >
                <span>{link.label}</span>
                {link.badge !== null && link.badge !== undefined && (
                  <span
                    className={`px-1.5 py-0.5 text-[10px] font-bold tabular-nums rounded-full ${
                      isActive
                        ? "bg-[#F43F5E] text-white"
                        : "bg-[#FFE4E6] text-[#BE123C]"
                    }`}
                  >
                    {link.badge}
                  </span>
                )}
              </Link>
            );
          })}
        </nav>

        {/* Right: Notification Bell + Dark User Profile Pill + Logout */}
        <div className="flex items-center gap-2 shrink-0">
          {userRole === "librarian" && (
            <button
              type="button"
              onClick={onAlertClick}
              className="relative h-10 w-10 flex items-center justify-center rounded-full bg-[#F4F5F9] border border-[#ECEEF4] text-[#5A6072] hover:text-[#111827] hover:bg-[#EAEDF5] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2457F5] transition-colors cursor-pointer"
              aria-label={
                overdueCount > 0
                  ? `Overdue alerts (${overdueCount} active)`
                  : "Overdue alerts"
              }
              title="Overdue equipment queue"
            >
              <Bell className="h-4 w-4" />
              {overdueCount > 0 && (
                <span className="absolute top-2 right-2.5 h-2 w-2 rounded-full bg-[#F43F5E] ring-2 ring-white" />
              )}
            </button>
          )}

          {/* Dark Charcoal User Profile Pill */}
          <div
            className="hidden sm:flex items-center gap-2.5 bg-[#1A1D23] text-white rounded-full pl-1.5 pr-4 py-1.5 shadow-sm"
            title={`${userEmail} (${userRole})`}
          >
            <div
              className="h-7 w-7 rounded-full bg-[#2457F5] text-white font-bold text-xs flex items-center justify-center shrink-0"
              aria-hidden="true"
            >
              {userInitial}
            </div>
            <span className="text-xs font-semibold truncate max-w-[140px] capitalize">
              {displayName}
            </span>
          </div>

          {onLogout && (
            <button
              type="button"
              onClick={onLogout}
              className="h-10 w-10 flex items-center justify-center rounded-full bg-[#F4F5F9] border border-[#ECEEF4] text-[#5A6072] hover:text-[#BE123C] hover:bg-[#FFF1F2] hover:border-[#FECDD3] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2457F5] transition-colors cursor-pointer"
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
