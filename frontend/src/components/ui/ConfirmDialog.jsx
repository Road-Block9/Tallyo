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
            className="p-3 rounded-xl bg-[#FFF1F2] border border-[#FECDD3] text-xs text-[#BE123C] flex items-start gap-2.5"
            role="alert"
          >
            <AlertCircle className="h-4 w-4 shrink-0 text-[#F43F5E] mt-0.5" aria-hidden="true" />
            <div className="flex-1 font-medium leading-relaxed">{error}</div>
          </div>
        )}

        {/* Main description */}
        <p className="text-sm text-[#5A6072] leading-relaxed">{description}</p>

        {/* Optional Warning Notice */}
        {warningText && (
          <div className="p-3 rounded-xl bg-[#FFFBEB] border border-[#FDE68A] text-xs text-[#B45309] flex items-start gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0 text-[#F59E0B] mt-0.5" aria-hidden="true" />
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
