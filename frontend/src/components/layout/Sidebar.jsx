import React, { useEffect } from "react";
import { Link, useLocation } from "react-router-dom";
import {
  LayoutDashboard,
  Package,
  ArrowLeftRight,
  Users,
  AlertTriangle,
  BookOpen,
  X,
} from "lucide-react";

/**
 * Sidebar navigation component for Tallyo.
 * Features:
 * - High-contrast dark slate styling (bg-slate-900)
 * - Role-based link separation (Librarian vs Member)
 * - Active parent route matching (supports nested child pages)
 * - Dynamic overdue alert badge without fabricated counts (hidden if 0)
 * - Mobile responsive off-canvas drawer with ESC key and backdrop dismissal
 * - Body scroll locking during mobile drawer activation
 */
export function Sidebar({
  role = "librarian",
  overdueCount = 0,
  isOpen = false,
  onClose,
}) {
  const location = useLocation();

  // Close mobile drawer automatically when route changes
  useEffect(() => {
    if (isOpen && onClose) {
      onClose();
    }
  }, [location.pathname]); // eslint-disable-line react-hooks/exhaustive-deps

  // Keyboard accessibility: Dismiss on Escape key
  useEffect(() => {
    const handleKeyDown = (e) => {
      if (e.key === "Escape" && isOpen && onClose) {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, onClose]);

  // Prevent background scrolling on mobile when drawer is active
  useEffect(() => {
    if (isOpen) {
      document.body.style.overflow = "hidden";
    } else {
      document.body.style.overflow = "";
    }
    return () => {
      document.body.style.overflow = "";
    };
  }, [isOpen]);

  const librarianLinks = [
    { path: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
    { path: "/items", label: "Equipment", icon: Package },
    { path: "/loans", label: "Loans", icon: ArrowLeftRight },
    { path: "/custodians", label: "Custodians", icon: Users },
    {
      path: "/alerts",
      label: "Overdue Alerts",
      icon: AlertTriangle,
      badge: overdueCount > 0 ? overdueCount : null,
    },
  ];

  const memberLinks = [
    { path: "/items", label: "Equipment", icon: Package },
    { path: "/my-loans", label: "My Loans", icon: BookOpen },
  ];

  const links = role === "member" ? memberLinks : librarianLinks;

  return (
    <>
      {/* Mobile Backdrop */}
      {isOpen && (
        <div
          className="fixed inset-0 z-40 bg-slate-950/60 lg:hidden transition-opacity"
          onClick={onClose}
          aria-hidden="true"
        />
      )}

      {/* Sidebar Container */}
      <aside
        id="application-sidebar"
        className={`fixed top-0 bottom-0 left-0 z-50 w-60 bg-slate-900 text-slate-100 flex flex-col justify-between border-r border-slate-800 transition-transform duration-200 ease-in-out lg:translate-x-0 ${
          isOpen ? "translate-x-0" : "-translate-x-full"
        }`}
        aria-label="Sidebar navigation"
      >
        <div>
          {/* Brand Header */}
          <div className="h-14 px-5 flex items-center justify-between border-b border-slate-800">
            <Link
              to={role === "librarian" ? "/dashboard" : "/items"}
              className="flex items-center gap-2.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400 rounded"
              onClick={onClose}
              title="Tallyo - Equipment Lending Management"
            >
              <span className="h-2 w-2 rounded-full bg-emerald-500 shrink-0" aria-hidden="true" />
              <div>
                <span className="text-base font-bold tracking-tight text-white">Tallyo</span>
                <span className="block text-[10px] font-medium text-slate-400 uppercase tracking-wider">
                  Equipment Lending
                </span>
              </div>
            </Link>

            {/* Mobile Close Button */}
            <button
              type="button"
              onClick={onClose}
              className="lg:hidden p-1.5 rounded text-slate-400 hover:text-white hover:bg-slate-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white cursor-pointer"
              aria-label="Close navigation sidebar"
            >
              <X className="h-5 w-5" />
            </button>
          </div>

          {/* Navigation Links */}
          <nav className="p-3 space-y-1" aria-label="Main Navigation">
            <div className="px-3 pt-2 pb-1.5 text-[11px] font-semibold text-slate-400 uppercase tracking-wider">
              {role === "member" ? "Borrower Portal" : "Operations"}
            </div>

            {links.map((link) => {
              const Icon = link.icon;
              // Active matching: exact match or child route match (e.g. /items/123 matches /items)
              const isActive =
                location.pathname === link.path ||
                (link.path !== "/" && location.pathname.startsWith(`${link.path}/`));

              return (
                <Link
                  key={link.path}
                  to={link.path}
                  onClick={onClose}
                  aria-current={isActive ? "page" : undefined}
                  className={`w-full flex items-center justify-between px-3 py-2 text-sm rounded-md transition-colors duration-150 text-left font-medium select-none ${
                    isActive
                      ? "bg-slate-800 text-white border-l-2 border-emerald-500 rounded-l-none pl-2.5"
                      : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/60"
                  } focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400`}
                >
                  <div className="flex items-center gap-2.5">
                    <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                    <span>{link.label}</span>
                  </div>

                  {link.badge !== null && link.badge !== undefined && (
                    <span className="px-1.5 py-0.5 text-xs font-semibold tabular-nums rounded bg-red-600 text-white">
                      {link.badge}
                    </span>
                  )}
                </Link>
              );
            })}
          </nav>
        </div>

        {/* Footer Role Indicator */}
        <div className="p-4 border-t border-slate-800 text-xs text-slate-400">
          <div className="flex items-center justify-between">
            <span className="text-[11px] uppercase tracking-wider text-slate-400">Role</span>
            <span className="px-2 py-0.5 rounded text-[11px] font-semibold capitalize bg-slate-800 text-slate-300">
              {role}
            </span>
          </div>
        </div>
      </aside>
    </>
  );
}
