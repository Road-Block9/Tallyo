import React from "react";

/**
 * Reusable StatusBadge component for Tallyo.
 * Strictly adheres to backend lifecycle states:
 * - Requested (Pending librarian review)
 * - Issued (Currently checked out)
 * - Returned (Completed lending cycle)
 * - Lost (Decommissioned or reported lost)
 * Additional operational states:
 * - Overdue (Past due date)
 * - Available (Catalogue item ready for loan request)
 * - Archived (Catalogue item retired)
 */
export function StatusBadge({ status, label, className = "", size = "md" }) {
  const normalized = (status || "").toLowerCase().trim();

  const configs = {
    requested: {
      label: label || "Requested",
      bg: "bg-amber-50",
      text: "text-amber-800",
      border: "border-amber-200",
      dot: "bg-amber-500",
    },
    issued: {
      label: label || "Issued",
      bg: "bg-sky-50",
      text: "text-sky-800",
      border: "border-sky-200",
      dot: "bg-sky-500",
    },
    returned: {
      label: label || "Returned",
      bg: "bg-emerald-50",
      text: "text-emerald-800",
      border: "border-emerald-200",
      dot: "bg-emerald-600",
    },
    lost: {
      label: label || "Lost",
      bg: "bg-slate-100",
      text: "text-slate-700",
      border: "border-slate-300",
      dot: "bg-slate-500",
    },
    overdue: {
      label: label || "Overdue",
      bg: "bg-red-50",
      text: "text-red-800",
      border: "border-red-200",
      dot: "bg-red-600",
    },
    available: {
      label: label || "Available",
      bg: "bg-emerald-50",
      text: "text-emerald-800",
      border: "border-emerald-200",
      dot: "bg-emerald-600",
    },
    unavailable: {
      label: label || "Unavailable",
      bg: "bg-slate-100",
      text: "text-slate-600",
      border: "border-slate-200",
      dot: "bg-slate-400",
    },
    archived: {
      label: label || "Archived",
      bg: "bg-slate-100",
      text: "text-slate-600",
      border: "border-slate-200",
      dot: "bg-slate-400",
    },
  };

  const config = configs[normalized] || {
    label: label || status || "Unknown",
    bg: "bg-slate-50",
    text: "text-slate-700",
    border: "border-slate-200",
    dot: "bg-slate-400",
  };

  const sizeClasses = {
    sm: "px-2 py-0.5 text-xs gap-1.5",
    md: "px-2.5 py-1 text-xs gap-1.5",
  };

  return (
    <span
      className={`inline-flex items-center font-medium rounded border ${config.bg} ${
        config.text
      } ${config.border} ${sizeClasses[size] || sizeClasses.md} ${className}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full shrink-0 ${config.dot}`} aria-hidden="true" />
      <span>{config.label}</span>
    </span>
  );
}
