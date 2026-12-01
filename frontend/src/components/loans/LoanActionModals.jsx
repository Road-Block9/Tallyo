import React, { useState, useEffect } from "react";
import { Modal } from "../ui/Modal";
import { Button } from "../ui/Button";
import { Input } from "../ui/Input";
import { AlertCircle, Calendar, FileText, UserCheck, AlertTriangle } from "lucide-react";
import { ApiError } from "../../api/client";

// Tomorrow's date string YYYY-MM-DD for min date picker constraint
const getTomorrowString = () => {
  const d = new Date();
  d.setDate(d.getDate() + 1);
  return d.toISOString().split("T")[0];
};

/**
 * Modal dialog for Librarians to issue an existing requested loan.
 */
export function IssueLoanModal({ isOpen, onClose, loan, onConfirm }) {
  const [dueDate, setDueDate] = useState("");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    if (isOpen) {
      // Default to 14 days in the future
      const defaultDue = new Date();
      defaultDue.setDate(defaultDue.getDate() + 14);
      setDueDate(defaultDue.toISOString().split("T")[0]);
      setNotes("");
      setError(null);
      setIsSubmitting(false);
    }
  }, [isOpen]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!dueDate) {
      setError("A future due date is required to issue a loan.");
      return;
    }
    if (notes && notes.length > 1000) {
      setError("Librarian notes cannot exceed 1000 characters.");
      return;
    }

    setIsSubmitting(true);
    setError(null);
    try {
      await onConfirm({
        due_date: dueDate,
        notes: notes.trim() || undefined,
      });
      onClose();
    } catch (err) {
      setError(err.message || "Failed to issue equipment loan.");
    } finally {
      setIsSubmitting(false);
    }
  };

  if (!loan) return null;

  return (
    <Modal
      isOpen={isOpen}
      onClose={isSubmitting ? undefined : onClose}
      title="Issue Equipment Loan"
      description={`Fulfill loan request #${loan.id} for ${loan.borrower?.email || "member"}.`}
      maxWidth="max-w-md"
    >
      <form onSubmit={handleSubmit} className="space-y-4 font-sans">
        {error && (
          <div
            className="p-3 rounded-md bg-red-50 border border-red-200 text-xs text-red-800 flex items-start gap-2.5"
            role="alert"
          >
            <AlertCircle className="h-4 w-4 shrink-0 text-red-600 mt-0.5" aria-hidden="true" />
            <div className="flex-1 font-medium leading-relaxed">{error}</div>
          </div>
        )}

        {/* Equipment & Borrower Summary */}
        <div className="p-3 rounded-md bg-[#F8F9FC] border border-[#ECEEF4] space-y-1.5 text-xs">
          <div className="flex justify-between">
            <span className="text-slate-500 font-medium">Equipment:</span>
            <span className="font-semibold text-slate-900">
              {loan.item?.title} ({loan.item?.code})
            </span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-500 font-medium">Borrower:</span>
            <span className="text-slate-800">{loan.borrower?.email}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-500 font-medium">Requested:</span>
            <span className="text-slate-600">
              {loan.requested_at ? new Date(loan.requested_at).toLocaleDateString() : "—"}
            </span>
          </div>
        </div>

        {/* Due Date Input */}
        <div>
          <Input
            id="issue-due-date"
            label="Due Date"
            type="date"
            icon={Calendar}
            min={getTomorrowString()}
            value={dueDate}
            onChange={(e) => setDueDate(e.target.value)}
            required
            disabled={isSubmitting}
            hint="Set the date by which the borrower must return the asset."
          />
        </div>

        {/* Optional Notes */}
        <div className="space-y-1.5">
          <label htmlFor="issue-notes" className="block text-xs font-semibold text-slate-700">
            Librarian Notes <span className="font-normal text-slate-500">(Optional)</span>
          </label>
          <textarea
            id="issue-notes"
            rows={3}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            maxLength={1000}
            placeholder="Add internal fulfillment remarks or equipment condition notes..."
            className="block w-full rounded-xl border border-[#E2E6F0] p-2 text-xs text-slate-900 placeholder:text-slate-400 focus:border-[#2457F5] focus:ring-1 focus:ring-[#2457F5] focus:outline-none"
            disabled={isSubmitting}
          />
        </div>

        {/* Actions */}
        <div className="flex items-center justify-end gap-2.5 pt-3 border-t border-slate-100">
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={onClose}
            disabled={isSubmitting}
          >
            Cancel
          </Button>
          <Button
            type="submit"
            variant="affirmative"
            size="sm"
            icon={UserCheck}
            isLoading={isSubmitting}
          >
            Issue Loan
          </Button>
        </div>
      </form>
    </Modal>
  );
}

/**
 * Modal dialog for Librarians to process equipment return.
 */
export function ReturnLoanModal({ isOpen, onClose, loan, onConfirm }) {
  const [notes, setNotes] = useState("");
  const [error, setError] = useState(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    if (isOpen) {
      setNotes("");
      setError(null);
      setIsSubmitting(false);
    }
  }, [isOpen]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (notes && notes.length > 1000) {
      setError("Return notes cannot exceed 1000 characters.");
      return;
    }
    setIsSubmitting(true);
    setError(null);
    try {
      await onConfirm({
        notes: notes.trim() || undefined,
      });
      onClose();
    } catch (err) {
      setError(err.message || "Failed to return equipment loan.");
    } finally {
      setIsSubmitting(false);
    }
  };

  if (!loan) return null;

  return (
    <Modal
      isOpen={isOpen}
      onClose={isSubmitting ? undefined : onClose}
      title="Return Equipment"
      description={`Process check-in and return of loan #${loan.id}.`}
      maxWidth="max-w-md"
    >
      <form onSubmit={handleSubmit} className="space-y-4 font-sans">
        {error && (
          <div
            className="p-3 rounded-md bg-red-50 border border-red-200 text-xs text-red-800 flex items-start gap-2.5"
            role="alert"
          >
            <AlertCircle className="h-4 w-4 shrink-0 text-red-600 mt-0.5" aria-hidden="true" />
            <div className="flex-1 font-medium leading-relaxed">{error}</div>
          </div>
        )}

        <div className="p-3 rounded-md bg-[#F8F9FC] border border-[#ECEEF4] space-y-1.5 text-xs">
          <div className="flex justify-between">
            <span className="text-slate-500 font-medium">Equipment:</span>
            <span className="font-semibold text-slate-900">
              {loan.item?.title} ({loan.item?.code})
            </span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-500 font-medium">Borrower:</span>
            <span className="text-slate-800">{loan.borrower?.email}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-500 font-medium">Due Date:</span>
            <span className={`font-medium ${loan.is_overdue ? "text-red-700" : "text-slate-700"}`}>
              {loan.due_date ? new Date(loan.due_date).toLocaleDateString() : "—"}
              {loan.is_overdue && " (Overdue)"}
            </span>
          </div>
        </div>

        <p className="text-xs text-slate-600 leading-relaxed">
          Confirming this return will transition the loan status to <strong>Returned</strong> and immediately return the equipment asset to active catalogue circulation.
        </p>

        {/* Optional Notes */}
        <div className="space-y-1.5">
          <label htmlFor="return-notes" className="block text-xs font-semibold text-slate-700">
            Librarian Return Notes <span className="font-normal text-slate-500">(Optional)</span>
          </label>
          <textarea
            id="return-notes"
            rows={3}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            maxLength={1000}
            placeholder="Record equipment inspection notes or condition remarks..."
            className="block w-full rounded-xl border border-[#E2E6F0] p-2 text-xs text-slate-900 placeholder:text-slate-400 focus:border-[#2457F5] focus:ring-1 focus:ring-[#2457F5] focus:outline-none"
            disabled={isSubmitting}
          />
        </div>

        {/* Actions */}
        <div className="flex items-center justify-end gap-2.5 pt-3 border-t border-slate-100">
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={onClose}
            disabled={isSubmitting}
          >
            Cancel
          </Button>
          <Button
            type="submit"
            variant="affirmative"
            size="sm"
            isLoading={isSubmitting}
          >
            Confirm Return
          </Button>
        </div>
      </form>
    </Modal>
  );
}

/**
 * Modal dialog for Librarians to mark an issued loan as Lost.
 */
export function MarkLostModal({ isOpen, onClose, loan, onConfirm }) {
  const [notes, setNotes] = useState("");
  const [error, setError] = useState(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    if (isOpen) {
      setNotes("");
      setError(null);
      setIsSubmitting(false);
    }
  }, [isOpen]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (notes && notes.length > 1000) {
      setError("Return notes cannot exceed 1000 characters.");
      return;
    }
    setIsSubmitting(true);
    setError(null);
    try {
      await onConfirm({
        notes: notes.trim() || undefined,
      });
      onClose();
    } catch (err) {
      setError(err.message || "Failed to mark equipment as lost.");
    } finally {
      setIsSubmitting(false);
    }
  };

  if (!loan) return null;

  return (
    <Modal
      isOpen={isOpen}
      onClose={isSubmitting ? undefined : onClose}
      title="Mark Equipment as Lost"
      maxWidth="max-w-md"
    >
      <form onSubmit={handleSubmit} className="space-y-4 font-sans">
        {error && (
          <div
            className="p-3 rounded-md bg-red-50 border border-red-200 text-xs text-red-800 flex items-start gap-2.5"
            role="alert"
          >
            <AlertCircle className="h-4 w-4 shrink-0 text-red-600 mt-0.5" aria-hidden="true" />
            <div className="flex-1 font-medium leading-relaxed">{error}</div>
          </div>
        )}

        <div className="p-3 rounded-md bg-red-50 border border-red-200 text-xs text-red-950 flex items-start gap-2">
          <AlertTriangle className="h-4 w-4 shrink-0 text-red-600 mt-0.5" aria-hidden="true" />
          <div className="leading-relaxed">
            <strong>Permanent Decommission Warning:</strong> Marking loan #{loan.id} as Lost transitions the loan to <strong>Lost</strong> and automatically archives the asset (<strong>{loan.item?.code}</strong>) from active circulation.
          </div>
        </div>

        {/* Optional Notes */}
        <div className="space-y-1.5">
          <label htmlFor="lost-notes" className="block text-xs font-semibold text-slate-700">
            Incident Notes <span className="font-normal text-slate-500">(Optional)</span>
          </label>
          <textarea
            id="lost-notes"
            rows={3}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            maxLength={1000}
            placeholder="Record incident details, communication with borrower, or police report info..."
            className="block w-full rounded-xl border border-[#E2E6F0] p-2 text-xs text-slate-900 placeholder:text-slate-400 focus:border-[#2457F5] focus:ring-1 focus:ring-[#2457F5] focus:outline-none"
            disabled={isSubmitting}
          />
        </div>

        {/* Actions */}
        <div className="flex items-center justify-end gap-2.5 pt-3 border-t border-slate-100">
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={onClose}
            disabled={isSubmitting}
          >
            Cancel
          </Button>
          <Button
            type="submit"
            variant="destructive"
            size="sm"
            isLoading={isSubmitting}
          >
            Mark as Lost
          </Button>
        </div>
      </form>
    </Modal>
  );
}

/**
 * Modal dialog for Librarians to create and directly issue a walk-in loan.
 */
export function DirectLoanModal({
  isOpen,
  onClose,
  availableItems = [],
  borrowerSuggestions = [],
  onConfirm,
}) {
  const [itemId, setItemId] = useState("");
  const [borrowerId, setBorrowerId] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    if (isOpen) {
      setItemId(availableItems[0]?.id ? String(availableItems[0].id) : "");
      setBorrowerId("");
      const defaultDue = new Date();
      defaultDue.setDate(defaultDue.getDate() + 14);
      setDueDate(defaultDue.toISOString().split("T")[0]);
      setNotes("");
      setError(null);
      setIsSubmitting(false);
    }
  }, [isOpen, availableItems]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!itemId) {
      setError("Please select an available equipment asset.");
      return;
    }
    const bId = parseInt(borrowerId, 10);
    if (!bId || bId <= 0) {
      setError("Please enter a valid positive numeric Borrower Member ID.");
      return;
    }
    if (!dueDate) {
      setError("Please set a future due date.");
      return;
    }
    if (notes && notes.length > 1000) {
      setError("Inspection notes cannot exceed 1000 characters.");
      return;
    }

    setIsSubmitting(true);
    setError(null);
    try {
      await onConfirm({
        item_id: parseInt(itemId, 10),
        borrower_id: bId,
        due_date: dueDate,
        notes: notes.trim() || undefined,
      });
      onClose();
    } catch (err) {
      setError(err.message || "Failed to create direct loan.");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <Modal
      isOpen={isOpen}
      onClose={isSubmitting ? undefined : onClose}
      title="Direct Loan Issuance"
      description="Issue a walk-in equipment loan directly to an eligible borrower."
      maxWidth="max-w-md"
    >
      <form onSubmit={handleSubmit} className="space-y-4 font-sans">
        {error && (
          <div
            className="p-3 rounded-md bg-red-50 border border-red-200 text-xs text-red-800 flex items-start gap-2.5"
            role="alert"
          >
            <AlertCircle className="h-4 w-4 shrink-0 text-red-600 mt-0.5" aria-hidden="true" />
            <div className="flex-1 font-medium leading-relaxed">{error}</div>
          </div>
        )}

        {/* Equipment Selection */}
        <div className="space-y-1.5">
          <label htmlFor="direct-item-select" className="block text-xs font-semibold text-slate-700">
            Available Equipment Asset <span className="text-red-500">*</span>
          </label>
          <select
            id="direct-item-select"
            value={itemId}
            onChange={(e) => setItemId(e.target.value)}
            className="w-full h-9 rounded-xl border border-[#E2E6F0] bg-white px-3 text-xs text-slate-800 focus:border-[#2457F5] focus:ring-1 focus:ring-[#2457F5] focus:outline-none"
            required
            disabled={isSubmitting}
          >
            {availableItems.length === 0 ? (
              <option value="">No available equipment assets in catalogue</option>
            ) : (
              availableItems.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.title} ({item.code}) — {item.category}
                </option>
              ))
            )}
          </select>
        </div>

        {/* Borrower Member ID Input */}
        <div>
          <Input
            id="direct-borrower-id"
            label="Borrower Member ID"
            type="number"
            min={1}
            value={borrowerId}
            onChange={(e) => setBorrowerId(e.target.value)}
            placeholder="e.g. 2"
            hint="Enter the numeric account ID of the registered borrower member."
            required
            disabled={isSubmitting}
            list="borrower-suggestions"
          />
          {borrowerSuggestions.length > 0 && (
            <datalist id="borrower-suggestions">
              {borrowerSuggestions.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.email} (ID #{b.id})
                </option>
              ))}
            </datalist>
          )}
        </div>

        {/* Due Date */}
        <div>
          <Input
            id="direct-due-date"
            label="Due Date"
            type="date"
            icon={Calendar}
            min={getTomorrowString()}
            value={dueDate}
            onChange={(e) => setDueDate(e.target.value)}
            required
            disabled={isSubmitting}
          />
        </div>

        {/* Optional Notes */}
        <div className="space-y-1.5">
          <label htmlFor="direct-notes" className="block text-xs font-semibold text-slate-700">
            Librarian Notes <span className="font-normal text-slate-500">(Optional)</span>
          </label>
          <textarea
            id="direct-notes"
            rows={2}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            maxLength={1000}
            placeholder="Walk-in counter issuance remarks..."
            className="block w-full rounded-xl border border-[#E2E6F0] p-2 text-xs text-slate-900 placeholder:text-slate-400 focus:border-[#2457F5] focus:ring-1 focus:ring-[#2457F5] focus:outline-none"
            disabled={isSubmitting}
          />
        </div>

        {/* Actions */}
        <div className="flex items-center justify-end gap-2.5 pt-3 border-t border-slate-100">
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={onClose}
            disabled={isSubmitting}
          >
            Cancel
          </Button>
          <Button
            type="submit"
            variant="affirmative"
            size="sm"
            isLoading={isSubmitting}
            disabled={availableItems.length === 0}
          >
            Issue Direct Loan
          </Button>
        </div>
      </form>
    </Modal>
  );
}
