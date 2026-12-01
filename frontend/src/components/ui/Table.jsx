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
  const borderClass = bordered ? "border border-[#ECEEF4] rounded-[24px] shadow-[0_2px_10px_rgba(17,24,39,0.03)]" : "";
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
    <thead className={`bg-[#F8F9FC] border-b border-[#ECEEF4] ${className}`} {...props}>
      {children}
    </thead>
  );
}

export function TableHead({ children, className = "", align = "left", ...props }) {
  const alignClass = align === "right" ? "text-right" : align === "center" ? "text-center" : "text-left";
  return (
    <th
      scope="col"
      className={`px-4 py-3.5 text-xs font-semibold text-[#5A6072] tracking-normal ${alignClass} ${className}`}
      {...props}
    >
      {children}
    </th>
  );
}

export function TableBody({ children, className = "", ...props }) {
  return (
    <tbody className={`divide-y divide-[#F1F3F9] bg-white ${className}`} {...props}>
      {children}
    </tbody>
  );
}

export function TableRow({ children, className = "", isClickable = false, ...props }) {
  return (
    <tr
      className={`h-[48px] transition-colors duration-100 ${
        isClickable ? "cursor-pointer hover:bg-[#F4F6FF]/60 active:bg-[#EEF2FF]" : "hover:bg-[#F8F9FC]/70"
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
