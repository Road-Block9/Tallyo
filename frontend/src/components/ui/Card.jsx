import React from "react";

/**
 * Reusable Card primitive for Tallyo (Colorful UI Redesign).
 * Soft rounded-[24px] white cards with subtle #ECEEF4 border and clean elevation.
 */
export function Card({ children, className = "", ...props }) {
  return (
    <div
      className={`bg-white border border-[#ECEEF4] rounded-[24px] p-5 sm:p-6 shadow-[0_2px_10px_rgba(17,24,39,0.03)] ${className}`}
      {...props}
    >
      {children}
    </div>
  );
}

export function CardHeader({ children, className = "", ...props }) {
  return (
    <div className={`space-y-1 mb-4 ${className}`} {...props}>
      {children}
    </div>
  );
}

export function CardTitle({ children, className = "", ...props }) {
  return (
    <h3
      className={`text-base font-bold text-[#111827] tracking-tight ${className}`}
      {...props}
    >
      {children}
    </h3>
  );
}

export function CardDescription({ children, className = "", ...props }) {
  return (
    <p className={`text-xs text-[#6B7280] ${className}`} {...props}>
      {children}
    </p>
  );
}

export function CardContent({ children, className = "", ...props }) {
  return (
    <div className={className} {...props}>
      {children}
    </div>
  );
}

/**
 * KpiCard primitive for secondary/list views.
 */
export function KpiCard({ title, value, helper, isNegative = false, className = "" }) {
  return (
    <div
      className={`bg-white border border-[#ECEEF4] rounded-2xl p-4 sm:p-5 flex flex-col justify-between shadow-[0_2px_10px_rgba(17,24,39,0.03)] ${className}`}
    >
      <span className="text-xs font-semibold text-[#6B7280]">{title}</span>
      <div className="mt-2 flex items-baseline justify-between">
        <span
          className={`text-2xl lg:text-3xl font-bold tracking-tight tabular-nums ${
            isNegative ? "text-[#F43F5E]" : "text-[#111827]"
          }`}
        >
          {value}
        </span>
      </div>
      {helper && <span className="text-xs text-[#6B7280] mt-1">{helper}</span>}
    </div>
  );
}
