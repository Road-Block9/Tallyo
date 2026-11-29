import React from "react";

/**
 * Reusable Card primitive for Tallyo.
 * Flat, crisp 1px solid borders, rounded-md, zero drop shadows.
 */
export function Card({ children, className = "", ...props }) {
  return (
    <div
      className={`bg-white border border-slate-200 rounded-md p-5 shadow-none ${className}`}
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
      className={`text-base font-semibold text-slate-900 tracking-tight ${className}`}
      {...props}
    >
      {children}
    </h3>
  );
}

export function CardDescription({ children, className = "", ...props }) {
  return (
    <p className={`text-xs text-slate-500 ${className}`} {...props}>
      {children}
    </p>
  );
}

export function CardContent({ children, className = "", ...props }) {
  return <div className={className} {...props}>{children}</div>;
}

/**
 * KpiCard primitive:
 * Direct, functional metric display with tabular numerals.
 * Intentionally avoids unnecessary decorative gradient icons or glowing effects.
 */
export function KpiCard({ title, value, helper, isNegative = false, className = "" }) {
  return (
    <div
      className={`bg-white border border-slate-200 rounded-md p-4 flex flex-col justify-between ${className}`}
    >
      <span className="text-xs font-semibold text-slate-500">{title}</span>
      <div className="mt-2 flex items-baseline justify-between">
        <span
          className={`text-2xl lg:text-3xl font-bold tracking-tight tabular-nums ${
            isNegative ? "text-red-600" : "text-slate-900"
          }`}
        >
          {value}
        </span>
      </div>
      {helper && <span className="text-xs text-slate-500 mt-1">{helper}</span>}
    </div>
  );
}
