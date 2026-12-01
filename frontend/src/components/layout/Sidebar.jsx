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
 * Mobile Off-Canvas Navigation Drawer for Tallyo (Colorful UI Redesign).
 * On desktop (lg+), primary navigation lives in the top horizontal pill Header.
 * On mobile/tablet (< lg), this drawer provides clean touch-friendly navigation.
 */
export function Sidebar({
  role = "librarian",
  overdueCount = 0,
  isOpen = false,
  onClose,
}) {
  const location = useLocation();

  useEffect(() => {
    if (isOpen && onClose) {
      onClose();
    }
  }, [location.pathname]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const handleKeyDown = (e) => {
      if (e.key === "Escape" && isOpen && onClose) {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, onClose]);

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
      {isOpen && (
        <div
          className="fixed inset-0 z-40 bg-[#16181D]/40 backdrop-blur-[2px] lg:hidden transition-opacity"
          onClick={onClose}
          aria-hidden="true"
        />
      )}

      <aside
        id="application-sidebar"
        className={`fixed top-0 bottom-0 left-0 z-50 w-64 bg-white text-[#111827] flex flex-col justify-between border-r border-[#ECEEF4] shadow-xl transition-transform duration-200 ease-in-out lg:hidden ${
          isOpen ? "translate-x-0" : "-translate-x-full"
        }`}
        aria-label="Mobile navigation"
      >
        <div>
          <div className="h-16 px-5 flex items-center justify-between border-b border-[#F1F3F9]">
            <Link
              to={role === "librarian" ? "/dashboard" : "/items"}
              className="flex items-center gap-2.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2457F5] rounded-lg"
              onClick={onClose}
            >
              <img
                src="/tallyo-logo.png"
                alt="Tallyo logo"
                className="h-9 w-9 object-contain shrink-0"
              />
              <span className="text-lg font-bold tracking-tight text-[#111827]">
                Tallyo
              </span>
            </Link>

            <button
              type="button"
              onClick={onClose}
              className="p-1.5 rounded-full text-[#9CA3AF] hover:text-[#111827] hover:bg-[#F3F5FA] cursor-pointer"
              aria-label="Close navigation sidebar"
            >
              <X className="h-5 w-5" />
            </button>
          </div>

          <nav className="p-3 space-y-1.5" aria-label="Main Navigation">
            {links.map((link) => {
              const Icon = link.icon;
              const isActive =
                location.pathname === link.path ||
                (link.path !== "/" && location.pathname.startsWith(`${link.path}/`));

              return (
                <Link
                  key={link.path}
                  to={link.path}
                  onClick={onClose}
                  aria-current={isActive ? "page" : undefined}
                  className={`w-full flex items-center justify-between px-4 py-2.5 text-sm rounded-full transition-colors ${
                    isActive
                      ? "bg-[#1A1D23] text-white font-semibold"
                      : "text-[#5A6072] hover:text-[#111827] hover:bg-[#F3F5FA] font-medium"
                  }`}
                >
                  <div className="flex items-center gap-2.5">
                    <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                    <span>{link.label}</span>
                  </div>
                  {link.badge !== null && link.badge !== undefined && (
                    <span className="px-2 py-0.5 text-[11px] font-bold tabular-nums rounded-full bg-[#F43F5E] text-white">
                      {link.badge}
                    </span>
                  )}
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="p-4 border-t border-[#F1F3F9] flex items-center justify-between text-xs text-[#6B7280]">
          <span>Role</span>
          <span className="px-2.5 py-0.5 rounded-full font-semibold capitalize bg-[#DBEAFE] text-[#1D4ED8]">
            {role}
          </span>
        </div>
      </aside>
    </>
  );
}
