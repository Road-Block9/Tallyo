import React from "react";

/**
 * Standardized PageHeader component across all Tallyo screens.
 * Provides clear typographic hierarchy and clean right-aligned operational action slots.
 */
export function PageHeader({ title, description, actions, children, className = "" }) {
  return (
    <div
      className={`flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-5 border-b border-slate-200 ${className}`}
    >
      <div className="space-y-1">
        <h1 className="text-lg sm:text-xl font-bold tracking-tight text-slate-900">
          {title}
        </h1>
        {description && (
          <p className="text-xs sm:text-sm text-slate-500 max-w-3xl leading-relaxed">
            {description}
          </p>
        )}
      </div>

      {(actions || children) && (
        <div className="flex items-center gap-2.5 shrink-0 flex-wrap">
          {actions || children}
        </div>
      )}
    </div>
  );
}
