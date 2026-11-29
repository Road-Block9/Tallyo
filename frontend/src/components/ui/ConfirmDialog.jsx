import React from "react";
import { Modal } from "./Modal";
import { Button } from "./Button";
import { AlertCircle, AlertTriangle } from "lucide-react";

/**
 * Reusable Confirmation Dialog for state transitions (e.g. archival, restoration).
 * Adheres to Technical Archive design principles:
 * - Clear explanation of impact
 * - Inline backend error presentation
 * - Protection against duplicate submissions
 */
export function ConfirmDialog({
  isOpen,
  onClose,
  onConfirm,
  title,
  description,
  warningText,
  confirmText = "Confirm",
  confirmVariant = "primary",
  confirmIcon,
  cancelText = "Cancel",
  isLoading = false,
  error = null,
}) {
  return (
    <Modal
      isOpen={isOpen}
      onClose={isLoading ? undefined : onClose}
      title={title}
      maxWidth="max-w-md"
    >
      <div className="space-y-4">
        {/* Error Callout if action failed */}
        {error && (
          <div
            className="p-3 rounded-md bg-red-50 border border-red-200 text-xs text-red-800 flex items-start gap-2.5"
            role="alert"
          >
            <AlertCircle className="h-4 w-4 shrink-0 text-red-600 mt-0.5" aria-hidden="true" />
            <div className="flex-1 font-medium leading-relaxed">{error}</div>
          </div>
        )}

        {/* Main description */}
        <p className="text-xs text-slate-600 leading-relaxed">{description}</p>

        {/* Optional Warning Notice */}
        {warningText && (
          <div className="p-3 rounded-md bg-amber-50 border border-amber-200 text-xs text-amber-900 flex items-start gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600 mt-0.5" aria-hidden="true" />
            <span className="leading-relaxed">{warningText}</span>
          </div>
        )}

        {/* Actions */}
        <div className="flex items-center justify-end gap-2.5 pt-2 border-t border-slate-100">
          <Button
            variant="secondary"
            size="sm"
            onClick={onClose}
            disabled={isLoading}
          >
            {cancelText}
          </Button>
          <Button
            variant={confirmVariant}
            size="sm"
            icon={confirmIcon}
            isLoading={isLoading}
            onClick={onConfirm}
          >
            {confirmText}
          </Button>
        </div>
      </div>
    </Modal>
  );
}
