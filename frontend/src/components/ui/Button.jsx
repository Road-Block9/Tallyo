import React from "react";

/**
 * Reusable Button component for Tallyo.
 * Supports primary, affirmative (emerald-700 for accessible 4.88:1 contrast),
 * secondary, destructive, and ghost variants.
 */
export function Button({
  children,
  variant = "primary",
  size = "md",
  icon: Icon,
  iconPosition = "left",
  isLoading = false,
  disabled = false,
  className = "",
  type = "button",
  onClick,
  ...props
}) {
  const baseClasses =
    "inline-flex items-center justify-center font-medium rounded-md transition-colors duration-150 select-none cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-900 focus-visible:ring-offset-2";

  const sizeClasses = {
    sm: "h-8 px-2.5 text-xs gap-1.5",
    md: "h-9 px-3.5 text-sm gap-2",
    lg: "h-10 px-4 text-sm gap-2",
  };

  const variantClasses = {
    primary:
      "bg-slate-900 text-white hover:bg-slate-800 active:bg-slate-950 border border-transparent shadow-none",
    affirmative:
      "bg-emerald-700 text-white hover:bg-emerald-800 active:bg-emerald-900 border border-transparent shadow-none",
    secondary:
      "bg-white text-slate-700 hover:bg-slate-50 active:bg-slate-100 border border-slate-300 shadow-none",
    destructive:
      "bg-red-600 text-white hover:bg-red-700 active:bg-red-800 border border-transparent shadow-none",
    destructiveSecondary:
      "bg-white text-red-700 hover:bg-red-50 active:bg-red-100 border border-red-300 shadow-none",
    ghost:
      "bg-transparent text-slate-700 hover:bg-slate-100 active:bg-slate-200 border border-transparent shadow-none",
  };

  return (
    <button
      type={type}
      disabled={disabled || isLoading}
      aria-busy={isLoading ? "true" : undefined}
      onClick={onClick}
      className={`${baseClasses} ${sizeClasses[size] || sizeClasses.md} ${
        variantClasses[variant] || variantClasses.primary
      } ${className}`}
      {...props}
    >
      {isLoading ? (
        <svg
          className="animate-spin -ml-0.5 h-4 w-4 text-current"
          xmlns="http://www.w3.org/2000/svg"
          fill="none"
          viewBox="0 0 24 24"
          aria-hidden="true"
        >
          <circle
            className="opacity-25"
            cx="12"
            cy="12"
            r="10"
            stroke="currentColor"
            strokeWidth="4"
          />
          <path
            className="opacity-75"
            fill="currentColor"
            d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
          />
        </svg>
      ) : Icon && iconPosition === "left" ? (
        <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
      ) : null}

      <span>{children}</span>

      {!isLoading && Icon && iconPosition === "right" ? (
        <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
      ) : null}
    </button>
  );
}
