import React, { useState } from "react";
import { Modal } from "../ui/Modal";
import { Button } from "../ui/Button";
import {
  RotateCcw,
  CheckCircle2,
  AlertTriangle,
  AlertCircle,
  Clock,
  RotateCw,
} from "lucide-react";
import { apiClient, ApiError } from "../../api/client";
import {
  Table,
  TableHeader,
  TableHead,
  TableBody,
  TableRow,
  TableCell,
} from "../ui/Table";

/**
 * Bulk Return Confirmation and Outcome Modal for Tallyo.
 * Follows Technical Archive design system:
 * - Clear selected loan summary before submission
 * - Optional shared librarian inspection notes
 * - Detailed per-loan outcome reporting (success, failed, unprocessed, unknown)
 * - Anti-AI-slop typography and zero decorative animations
 */
export function BulkReturnModal({
  isOpen,
  onClose,
  selectedLoans = [],
  onSuccess,
}) {
  const [notes, setNotes] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [generalError, setGeneralError] = useState(null);
  const [result, setResult] = useState(null);

  const resetState = () => {
    setNotes("");
    setGeneralError(null);
    setResult(null);
    setIsSubmitting(false);
  };

  const handleClose = () => {
    if (isSubmitting) return;
    if (result && result.returned_count > 0) {
      onSuccess?.();
    }
    resetState();
    onClose();
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (selectedLoans.length === 0 || isSubmitting) return;

    if (selectedLoans.length > 100) {
      setGeneralError("Bulk return limit exceeded: maximum 100 loans permitted per batch operation.");
      return;
    }
    if (notes && notes.length > 1000) {
      setGeneralError("Inspection notes cannot exceed 1000 characters.");
      return;
    }

    setIsSubmitting(true);
    setGeneralError(null);
    setResult(null);

    const payload = {
      loan_ids: selectedLoans.map((l) => l.id),
      notes: notes.trim() || undefined,
    };

    try {
      const data = await apiClient.bulkReturnLoans(payload);
      setResult(data);
      if (data.returned_count > 0) {
        onSuccess?.();
      }
    } catch (err) {
      if (err instanceof ApiError && err.data) {
        setResult(err.data);
      } else {
        setGeneralError(err.message || "Bulk return operation failed.");
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <Modal
      isOpen={isOpen}
      onClose={handleClose}
      title="Bulk Return Equipment Loans"
      description="Process simultaneous return and inventory check-in for selected active loans."
      maxWidth="max-w-xl"
    >
      <div className="space-y-4 text-xs font-sans">
        {/* Error notification if top-level error */}
        {generalError && (
          <div
            className="p-3 rounded-md bg-red-50 border border-red-200 text-red-900 flex items-start gap-2"
            role="alert"
          >
            <AlertCircle className="h-4 w-4 shrink-0 text-red-600 mt-0.5" aria-hidden="true" />
            <div className="flex-1">
              <span className="font-semibold block">Bulk Return Error</span>
              <span className="text-red-700">{generalError}</span>
            </div>
          </div>
        )}

        {/* Results Screen */}
        {result ? (
          <div className="space-y-4">
            {/* Outcome Banner */}
            {result.outcome === "success" ||
            (result.returned_count > 0 && result.failed_count === 0 && !result.unprocessed_count) ? (
              <div className="p-3.5 rounded-md bg-emerald-50 border border-emerald-200 text-emerald-900 flex items-center gap-2.5">
                <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" aria-hidden="true" />
                <div>
                  <span className="font-semibold block text-emerald-950">
                    All Loans Returned Successfully
                  </span>
                  <span>
                    Successfully checked in {result.returned_count} {result.returned_count === 1 ? "loan" : "loans"}. Equipment assets returned to active catalogue circulation.
                  </span>
                </div>
              </div>
            ) : result.outcome === "partial_success" ||
              (result.returned_count > 0 && result.failed_count > 0) ? (
              <div className="p-3.5 rounded-md bg-amber-50 border border-amber-200 text-amber-900 flex items-center gap-2.5">
                <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0" aria-hidden="true" />
                <div>
                  <span className="font-semibold block text-amber-950">
                    Partial Return Completed
                  </span>
                  <span>
                    Successfully returned {result.returned_count} {result.returned_count === 1 ? "loan" : "loans"}. {result.failed_count} {result.failed_count === 1 ? "loan" : "loans"} could not be returned.
                  </span>
                </div>
              </div>
            ) : result.outcome === "interrupted" || result.outcome === "uncertain" ? (
              <div className="p-3.5 rounded-md bg-red-50 border border-red-200 text-red-900 flex items-center gap-2.5">
                <AlertTriangle className="h-4 w-4 text-red-600 shrink-0" aria-hidden="true" />
                <div>
                  <span className="font-semibold block text-red-950">
                    Processing Interrupted or Uncertain
                  </span>
                  <span>
                    Transaction outcomes could not be confirmed for all items. Please refresh loan states before retrying.
                  </span>
                </div>
              </div>
            ) : (
              <div className="p-3.5 rounded-md bg-red-50 border border-red-200 text-red-900 flex items-center gap-2.5">
                <AlertCircle className="h-4 w-4 text-red-600 shrink-0" aria-hidden="true" />
                <div>
                  <span className="font-semibold block text-red-950">
                    Bulk Return Failed
                  </span>
                  <span>
                    None of the {result.total_requested || selectedLoans.length} selected loans could be returned. Inspect individual failure reasons below.
                  </span>
                </div>
              </div>
            )}

            {/* Metrics Breakdown */}
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 py-1">
              <div className="bg-slate-50 border border-slate-200 rounded p-2 text-center">
                <span className="text-[10px] uppercase font-semibold text-slate-500 block">
                  Requested
                </span>
                <span className="text-base font-bold text-slate-900 font-mono tabular-nums">
                  {result.total_requested ?? selectedLoans.length}
                </span>
              </div>
              <div className="bg-emerald-50 border border-emerald-200 rounded p-2 text-center">
                <span className="text-[10px] uppercase font-semibold text-emerald-700 block">
                  Returned
                </span>
                <span className="text-base font-bold text-emerald-800 font-mono tabular-nums">
                  {result.returned_count ?? 0}
                </span>
              </div>
              <div className="bg-red-50 border border-red-200 rounded p-2 text-center">
                <span className="text-[10px] uppercase font-semibold text-red-700 block">
                  Failed
                </span>
                <span className="text-base font-bold text-red-800 font-mono tabular-nums">
                  {result.failed_count ?? 0}
                </span>
              </div>
              <div className="bg-amber-50 border border-amber-200 rounded p-2 text-center">
                <span className="text-[10px] uppercase font-semibold text-amber-700 block">
                  Unprocessed
                </span>
                <span className="text-base font-bold text-amber-800 font-mono tabular-nums">
                  {result.unprocessed_count ?? 0}
                </span>
              </div>
            </div>

            {/* Per-Loan Outcome Table */}
            {result.results && result.results.length > 0 && (
              <div className="space-y-1.5">
                <span className="font-semibold text-slate-800 block text-[11px]">
                  Individual Transaction Outcomes ({result.results.length})
                </span>
                <div className="max-h-52 overflow-y-auto border border-slate-200 rounded">
                  <Table bordered={false} className="text-xs">
                    <TableHeader>
                      <TableRow>
                        <TableHead className="w-20">Loan</TableHead>
                        <TableHead className="w-28">Outcome</TableHead>
                        <TableHead>Details / Failure Reason</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {result.results.map((item, idx) => (
                        <TableRow key={idx}>
                          <TableCell isMono={true}>
                            #{item.loan_id}
                          </TableCell>
                          <TableCell>
                            {item.outcome === "success" ? (
                              <span className="inline-flex items-center gap-1 font-semibold text-emerald-700 bg-emerald-50 border border-emerald-200 px-1.5 py-0.5 rounded text-[11px]">
                                <CheckCircle2 className="h-3 w-3" />
                                Returned
                              </span>
                            ) : item.outcome === "failed" ? (
                              <span className="inline-flex items-center gap-1 font-semibold text-red-700 bg-red-50 border border-red-200 px-1.5 py-0.5 rounded text-[11px]">
                                <AlertCircle className="h-3 w-3" />
                                Failed
                              </span>
                            ) : item.outcome === "unprocessed" ? (
                              <span className="inline-flex items-center gap-1 font-semibold text-amber-700 bg-amber-50 border border-amber-200 px-1.5 py-0.5 rounded text-[11px]">
                                <Clock className="h-3 w-3" />
                                Unprocessed
                              </span>
                            ) : (
                              <span className="inline-flex items-center gap-1 font-semibold text-slate-600 bg-slate-100 border border-slate-200 px-1.5 py-0.5 rounded text-[11px]">
                                Unknown
                              </span>
                            )}
                          </TableCell>
                          <TableCell className="text-slate-700 text-xs">
                            {item.message || (item.outcome === "success" ? "Checked in successfully" : item.error_code || "—")}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>
              </div>
            )}

            {/* Results Footer */}
            <div className="flex items-center justify-end pt-3 border-t border-slate-100">
              <Button
                variant="affirmative"
                size="sm"
                onClick={handleClose}
              >
                Done
              </Button>
            </div>
          </div>
        ) : (
          /* Confirmation Form */
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="bg-slate-50 border border-slate-200 rounded p-3 text-slate-700 leading-relaxed">
              <p className="font-semibold text-slate-900 mb-1">
                Confirm Return of {selectedLoans.length} Equipment {selectedLoans.length === 1 ? "Loan" : "Loans"}
              </p>
              <p className="text-[11px] text-slate-600">
                Submitting this action will check in all selected equipment assets, update their status to <strong>returned</strong>, and make them available for new borrowing requests.
              </p>
            </div>

            {/* Selected Loans Preview */}
            <div className="space-y-1.5">
              <span className="font-semibold text-slate-800 block text-[11px]">
                Selected Loans ({selectedLoans.length})
              </span>
              <div className="max-h-40 overflow-y-auto border border-slate-200 rounded bg-white divide-y divide-slate-100">
                {selectedLoans.map((l) => (
                  <div key={l.id} className="p-2 flex items-center justify-between text-xs">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-slate-900 bg-slate-100 px-1 py-0.5 rounded border border-slate-200 font-semibold text-[11px]">
                        #{l.id}
                      </span>
                      <span className="font-semibold text-slate-900">
                        {l.item?.code || "—"}
                      </span>
                      <span className="text-slate-600 truncate max-w-[160px]" title={l.item?.title}>
                        {l.item?.title}
                      </span>
                    </div>
                    <span className="text-[11px] text-slate-500 font-medium truncate max-w-[160px]" title={l.borrower?.email}>
                      {l.borrower?.email}
                    </span>
                  </div>
                ))}
              </div>
            </div>

            {/* Optional Librarian Notes */}
            <div>
              <label htmlFor="bulk-notes" className="block font-semibold text-slate-700 mb-1 text-xs">
                Staff Return Notes <span className="font-normal text-slate-400">(Optional, applied to all selected returns)</span>
              </label>
              <textarea
                id="bulk-notes"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                maxLength={1000}
                rows={2}
                placeholder="e.g. Returned following weekend workshop; inspected and intact."
                className="w-full px-3 py-2 text-xs bg-white border border-slate-200 rounded text-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-800 transition-colors"
                disabled={isSubmitting}
              />
              <span className="text-[10px] text-slate-400 block text-right mt-0.5">
                {notes.length}/1000 characters
              </span>
            </div>

            {/* Form Actions */}
            <div className="flex items-center justify-end gap-2 pt-3 border-t border-slate-100">
              <Button
                type="button"
                variant="secondary"
                size="sm"
                onClick={handleClose}
                disabled={isSubmitting}
              >
                Cancel
              </Button>
              <Button
                type="submit"
                variant="affirmative"
                size="sm"
                icon={RotateCcw}
                disabled={isSubmitting || selectedLoans.length === 0}
                isLoading={isSubmitting}
              >
                {isSubmitting
                  ? "Returning loans..."
                  : `Return ${selectedLoans.length} ${selectedLoans.length === 1 ? "Loan" : "Loans"}`}
              </Button>
            </div>
          </form>
        )}
      </div>
    </Modal>
  );
}
