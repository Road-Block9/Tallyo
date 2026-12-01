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
      bg: "bg-[#FEF3C7]",
      text: "text-[#B45309]",
      border: "border-[#FDE68A]",
      dot: "bg-[#F59E0B]",
    },
    issued: {
      label: label || "Issued",
      bg: "bg-[#DBEAFE]",
      text: "text-[#1D4ED8]",
      border: "border-[#BFDBFE]",
      dot: "bg-[#2457F5]",
    },
    returned: {
      label: label || "Returned",
      bg: "bg-[#ECFCCB]",
      text: "text-[#3F6212]",
      border: "border-[#D9F99D]",
      dot: "bg-[#65A30D]",
    },
    lost: {
      label: label || "Lost",
      bg: "bg-[#F1F5F9]",
      text: "text-[#475569]",
      border: "border-[#E2E8F0]",
      dot: "bg-[#64748B]",
    },
    overdue: {
      label: label || "Overdue",
      bg: "bg-[#FFE4E6]",
      text: "text-[#BE123C]",
      border: "border-[#FECDD3]",
      dot: "bg-[#F43F5E]",
    },
    available: {
      label: label || "Available",
      bg: "bg-[#ECFCCB]",
      text: "text-[#3F6212]",
      border: "border-[#D9F99D]",
      dot: "bg-[#65A30D]",
    },
    unavailable: {
      label: label || "Unavailable",
      bg: "bg-[#F1F5F9]",
      text: "text-[#475569]",
      border: "border-[#E2E8F0]",
      dot: "bg-[#94A3B8]",
    },
    archived: {
      label: label || "Archived",
      bg: "bg-[#F1F5F9]",
      text: "text-[#475569]",
      border: "border-[#E2E8F0]",
      dot: "bg-[#94A3B8]",
    },
  };

  const config = configs[normalized] || {
    label: label || status || "Unknown",
    bg: "bg-[#F8F9FC]",
    text: "text-[#475569]",
    border: "border-[#E2E8F0]",
    dot: "bg-[#94A3B8]",
  };

  const sizeClasses = {
    sm: "px-2.5 py-0.5 text-[11px] gap-1.5",
    md: "px-3 py-1 text-xs gap-1.5",
  };

  return (
    <span
      className={`inline-flex items-center font-semibold rounded-full border ${config.bg} ${
        config.text
      } ${config.border} ${sizeClasses[size] || sizeClasses.md} ${className}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full shrink-0 ${config.dot}`} aria-hidden="true" />
      <span>{config.label}</span>
    </span>
  );
}
