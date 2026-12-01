import React from "react";

/**
 * Reusable Button component for Tallyo (Colorful UI Redesign).
 * Pill-shaped controls with vivid Royal Blue primary CTA and Dark Charcoal / White secondary options.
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
    "inline-flex items-center justify-center font-semibold rounded-full transition-all duration-150 select-none cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2457F5] focus-visible:ring-offset-2";

  const sizeClasses = {
    sm: "h-8 px-3.5 text-xs gap-1.5",
    md: "h-9 px-4 text-sm gap-2",
    lg: "h-10 px-5 text-sm gap-2",
  };

  const variantClasses = {
    primary:
      "bg-[#2457F5] text-white hover:bg-[#1D4ED8] active:bg-[#1E40AF] border border-transparent shadow-sm",
    affirmative:
      "bg-[#2457F5] text-white hover:bg-[#1D4ED8] active:bg-[#1E40AF] border border-transparent shadow-sm",
    dark:
      "bg-[#1A1D23] text-white hover:bg-[#2A2F3A] active:bg-[#111317] border border-transparent shadow-sm",
    secondary:
      "bg-white text-[#111827] hover:bg-[#F5F7FC] active:bg-[#EBEFF8] border border-[#E2E6F0] shadow-[0_1px_2px_rgba(17,24,39,0.03)]",
    destructive:
      "bg-[#F43F5E] text-white hover:bg-[#E11D48] active:bg-[#BE123C] border border-transparent shadow-sm",
    destructiveSecondary:
      "bg-white text-[#BE123C] hover:bg-[#FFF1F2] active:bg-[#FFE4E6] border border-[#FECDD3] shadow-[0_1px_2px_rgba(17,24,39,0.03)]",
    ghost:
      "bg-transparent text-[#5A6072] hover:text-[#111827] hover:bg-white/80 active:bg-white border border-transparent shadow-none",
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
