import React, { forwardRef } from "react";

/**
 * Reusable Input component for Tallyo.
 * Supports leading icons, hints, error messages, and accessible label bindings.
 */
export const Input = forwardRef(function Input(
  {
    id,
    label,
    error,
    hint,
    icon: Icon,
    endSlot,
    type = "text",
    className = "",
    disabled = false,
    required = false,
    ...props
  },
  ref
) {
  const inputId = id || (label ? `input-${label.toLowerCase().replace(/\s+/g, "-")}` : undefined);

  return (
    <div className="w-full space-y-1.5">
      {label && (
        <label
          htmlFor={inputId}
          className="block text-xs font-semibold text-slate-700 select-none"
        >
          {label}
          {required && <span className="text-red-500 ml-0.5" aria-hidden="true">*</span>}
        </label>
      )}

      <div className="relative rounded-md">
        {Icon && (
          <div className="pointer-events-none absolute inset-y-0 left-0 flex items-center pl-3 text-slate-400">
            <Icon className="h-4 w-4" aria-hidden="true" />
          </div>
        )}

        <input
          ref={ref}
          id={inputId}
          type={type}
          disabled={disabled}
          required={required}
          aria-required={required ? "true" : undefined}
          aria-invalid={error ? "true" : undefined}
          aria-describedby={
            error
              ? `${inputId}-error`
              : hint
              ? `${inputId}-hint`
              : undefined
          }
          className={`block w-full h-9 rounded-md border text-sm text-slate-900 bg-white placeholder:text-slate-400 transition-colors duration-150 focus:outline-none focus:ring-1 ${
            Icon ? "pl-9" : "pl-3"
          } ${endSlot ? "pr-9" : "pr-3"} ${
            error
              ? "border-red-400 focus:border-red-500 focus:ring-red-500 text-red-900"
              : "border-slate-300 focus:border-slate-900 focus:ring-slate-900"
          } disabled:bg-slate-50 disabled:text-slate-500 disabled:border-slate-200 disabled:cursor-not-allowed ${className}`}
          {...props}
        />

        {endSlot && (
          <div className="absolute inset-y-0 right-0 flex items-center pr-2.5">
            {endSlot}
          </div>
        )}
      </div>

      {error ? (
        <p id={`${inputId}-error`} className="text-xs text-red-600 mt-1" role="alert">
          {error}
        </p>
      ) : hint ? (
        <p id={`${inputId}-hint`} className="text-xs text-slate-500 mt-1">
          {hint}
        </p>
      ) : null}
    </div>
  );
});
