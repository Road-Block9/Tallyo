import React from "react";

/**
 * Reusable Table primitives for Tallyo.
 * Enforces:
 * - 42–44px row heights for optimal operational scanability
 * - Sentence-case sans-serif table headers (not uppercase monospace)
 * - Tabular numbers support for counts and dates
 * - Clean 1px slate-200 dividers and zero drop shadows
 */

export function Table({ children, className = "", containerClassName = "", bordered = true, ...props }) {
  const borderClass = bordered ? "border border-slate-200 rounded-md" : "";
  return (
    <div className={`w-full overflow-x-auto bg-white ${borderClass} ${containerClassName}`.trim()}>
      <table className={`w-full text-left border-collapse text-sm min-w-[640px] ${className}`} {...props}>
        {children}
      </table>
    </div>
  );
}

export function TableHeader({ children, className = "", ...props }) {
  return (
    <thead className={`bg-slate-50/80 border-b border-slate-200 ${className}`} {...props}>
      {children}
    </thead>
  );
}

export function TableHead({ children, className = "", align = "left", ...props }) {
  const alignClass = align === "right" ? "text-right" : align === "center" ? "text-center" : "text-left";
  return (
    <th
      scope="col"
      className={`px-4 py-3 text-xs font-semibold text-slate-600 tracking-normal ${alignClass} ${className}`}
      {...props}
    >
      {children}
    </th>
  );
}

export function TableBody({ children, className = "", ...props }) {
  return (
    <tbody className={`divide-y divide-slate-200 bg-white ${className}`} {...props}>
      {children}
    </tbody>
  );
}

export function TableRow({ children, className = "", isClickable = false, ...props }) {
  return (
    <tr
      className={`h-[44px] transition-colors duration-100 ${
        isClickable ? "cursor-pointer hover:bg-slate-50 active:bg-slate-100" : "hover:bg-slate-50/60"
      } ${className}`}
      {...props}
    >
      {children}
    </tr>
  );
}

export function TableCell({ children, className = "", align = "left", isMono = false, ...props }) {
  const alignClass = align === "right" ? "text-right tabular-nums" : align === "center" ? "text-center" : "text-left";
  const fontClass = isMono ? "font-mono text-xs font-semibold text-slate-900" : "text-slate-700";

  return (
    <td className={`px-4 py-2.5 text-sm align-middle ${alignClass} ${fontClass} ${className}`} {...props}>
      {children}
    </td>
  );
}
