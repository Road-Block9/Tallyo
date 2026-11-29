import React, { useState, useEffect, useCallback, useMemo } from "react";
import { Link, useNavigate } from "react-router-dom";
import { apiClient, ApiError } from "../api/client";
import { PageHeader } from "../components/ui/PageHeader";
import { Card } from "../components/ui/Card";
import { Button } from "../components/ui/Button";
import { StatusBadge } from "../components/ui/StatusBadge";
import { Table, TableHeader, TableHead, TableBody, TableRow, TableCell } from "../components/ui/Table";
import {
  IssueLoanModal,
  ReturnLoanModal,
  MarkLostModal,
  DirectLoanModal,
} from "../components/loans/LoanActionModals";
import {
  RefreshCw,
  Plus,
  Eye,
  AlertCircle,
  CheckCircle2,
  X,
  ChevronLeft,
  ChevronRight,
  UserCheck,
  RotateCcw,
  AlertTriangle,
} from "lucide-react";

export function LoanList() {
  const navigate = useNavigate();

  const [loans, setLoans] = useState([]);
  const [pagination, setPagination] = useState({
    page: 1,
    page_size: 20,
    total: 0,
    total_pages: 0,
    has_next: false,
    has_previous: false,
  });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [notification, setNotification] = useState(null);

  // Modals state
  const [issueTarget, setIssueTarget] = useState(null);
  const [returnTarget, setReturnTarget] = useState(null);
  const [lostTarget, setLostTarget] = useState(null);
  const [isDirectModalOpen, setIsDirectModalOpen] = useState(false);
  const [availableItems, setAvailableItems] = useState([]);

  const fetchLoans = useCallback(async (page = 1) => {
    setLoading(true);
    setError(null);
    try {
      const data = await apiClient.getLoans({ page, page_size: 20 });
      setLoans(data.loans || []);
      if (data.pagination) {
        setPagination(data.pagination);
      }
    } catch (err) {
      setError(err.message || "Failed to load loans.");
      setLoans([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchLoans(pagination.page);
  }, [fetchLoans, pagination.page]);

  // Load available items for Direct Loan modal when opening
  const handleOpenDirectModal = async () => {
    try {
      const data = await apiClient.getItems({ archived: false });
      const items = (data.items || []).filter((i) => i.is_available && !i.is_archived);
      setAvailableItems(items);
      setIsDirectModalOpen(true);
    } catch (err) {
      setNotification({
        type: "error",
        message: "Failed to load available equipment catalogue: " + err.message,
      });
    }
  };

  // Derive unique known borrower suggestions from existing loans
  const borrowerSuggestions = useMemo(() => {
    const map = new Map();
    loans.forEach((l) => {
      if (l.borrower && l.borrower.id) {
        map.set(l.borrower.id, l.borrower);
      }
    });
    return Array.from(map.values());
  }, [loans]);

  // Action handlers
  const handleIssueConfirm = async (payload) => {
    if (!issueTarget) return;
    await apiClient.issueLoan(issueTarget.id, payload);
    await fetchLoans(pagination.page);
    setNotification({
      type: "success",
      message: `Loan #${issueTarget.id} issued successfully to ${issueTarget.borrower?.email}.`,
    });
  };

  const handleReturnConfirm = async (payload) => {
    if (!returnTarget) return;
    await apiClient.returnLoan(returnTarget.id, payload);
    await fetchLoans(pagination.page);
    setNotification({
      type: "success",
      message: `Equipment for loan #${returnTarget.id} checked in and returned to active circulation.`,
    });
  };

  const handleLostConfirm = async (payload) => {
    if (!lostTarget) return;
    await apiClient.markLoanLost(lostTarget.id, payload);
    await fetchLoans(pagination.page);
    setNotification({
      type: "success",
      message: `Loan #${lostTarget.id} marked as lost. Asset '${lostTarget.item?.code}' automatically decommissioned/archived.`,
    });
  };

  const handleDirectConfirm = async (payload) => {
    const data = await apiClient.createDirectLoan(payload);
    await fetchLoans(1);
    setNotification({
      type: "success",
      message: `Direct walk-in loan created and issued successfully (Loan #${data.loan?.id}).`,
    });
  };

  return (
    <div className="space-y-5 font-sans">
      {/* Page Header */}
      <PageHeader
        title="Equipment Loan Management"
        description="Fulfill borrowing requests, track active circulation, process returns, and log equipment lifecycle transitions."
        actions={
          <div className="flex items-center gap-2.5">
            <Button
              variant="affirmative"
              size="sm"
              icon={Plus}
              onClick={handleOpenDirectModal}
            >
              New loan
            </Button>

            <Button
              variant="secondary"
              size="sm"
              icon={RefreshCw}
              isLoading={loading}
              onClick={() => fetchLoans(pagination.page)}
              title="Refresh loans list"
            >
              Refresh
            </Button>
          </div>
        }
      />

      {/* Notification Banner */}
      {notification && (
        <div
          className={`p-3.5 rounded-md text-xs flex items-center justify-between border ${
            notification.type === "success"
              ? "bg-emerald-50 border-emerald-200 text-emerald-900"
              : "bg-red-50 border-red-200 text-red-900"
          }`}
          role="status"
        >
          <div className="flex items-center gap-2">
            {notification.type === "success" ? (
              <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" aria-hidden="true" />
            ) : (
              <AlertCircle className="h-4 w-4 text-red-600 shrink-0" aria-hidden="true" />
            )}
            <span className="font-medium">{notification.message}</span>
          </div>
          <button
            type="button"
            onClick={() => setNotification(null)}
            className="text-slate-400 hover:text-slate-600 p-0.5 rounded transition-colors"
            aria-label="Dismiss message"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {/* Error Alert */}
      {error && (
        <div
          className="p-4 rounded-md bg-red-50 border border-red-200 text-xs text-red-800 flex items-start gap-2.5"
          role="alert"
        >
          <AlertCircle className="h-4 w-4 shrink-0 text-red-600 mt-0.5" aria-hidden="true" />
          <div className="flex-1">
            <p className="font-semibold text-red-900">Failed to load equipment loans</p>
            <p className="mt-0.5 text-red-700">{error}</p>
          </div>
          <Button variant="secondary" size="sm" onClick={() => fetchLoans(pagination.page)}>
            Retry
          </Button>
        </div>
      )}

      {/* Data Table */}
      {loading ? (
        <Card className="p-12 text-center">
          <div className="flex flex-col items-center justify-center gap-3">
            <svg
              className="animate-spin h-6 w-6 text-slate-800"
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
            <span className="text-xs font-semibold text-slate-600">
              Loading equipment loans...
            </span>
          </div>
        </Card>
      ) : loans.length === 0 ? (
        <Card className="p-12 text-center">
          <div className="max-w-sm mx-auto space-y-2">
            <h3 className="text-sm font-semibold text-slate-900">No equipment loans recorded</h3>
            <p className="text-xs text-slate-500 leading-relaxed">
              There are currently no borrowing requests or active equipment loans registered in the system.
            </p>
            <div className="pt-2">
              <Button variant="affirmative" size="sm" icon={Plus} onClick={handleOpenDirectModal}>
                Issue First Loan
              </Button>
            </div>
          </div>
        </Card>
      ) : (
        <div className="space-y-4">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-24">Loan ID</TableHead>
                <TableHead className="w-36">Equipment</TableHead>
                <TableHead>Borrower</TableHead>
                <TableHead className="w-28">Status</TableHead>
                <TableHead className="w-28">Requested</TableHead>
                <TableHead className="w-28">Issued</TableHead>
                <TableHead className="w-32">Due Date</TableHead>
                <TableHead className="w-48 text-right">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {loans.map((loan) => (
                <TableRow
                  key={loan.id}
                  isClickable={true}
                  onClick={() => navigate(`/loans/${loan.id}`)}
                >
                  <TableCell isMono={true}>
                    <span className="font-mono text-xs font-semibold text-slate-700">
                      #{loan.id}
                    </span>
                  </TableCell>
                  <TableCell>
                    <div>
                      <span className="font-mono text-xs font-semibold text-slate-900 bg-slate-100 px-1 py-0.5 rounded border border-slate-200 inline-block mr-1">
                        {loan.item?.code || "—"}
                      </span>
                      <span className="font-medium text-slate-800 text-xs block truncate max-w-[140px]" title={loan.item?.title}>
                        {loan.item?.title || "Unknown Asset"}
                      </span>
                    </div>
                  </TableCell>
                  <TableCell>
                    <span className="text-xs text-slate-700 truncate block max-w-[160px]" title={loan.borrower?.email}>
                      {loan.borrower?.email || `Member #${loan.borrower_id}`}
                    </span>
                  </TableCell>
                  <TableCell>
                    <StatusBadge
                      status={loan.is_overdue ? "overdue" : loan.status}
                      size="sm"
                    />
                  </TableCell>
                  <TableCell>
                    <span className="text-xs text-slate-600">
                      {loan.requested_at ? new Date(loan.requested_at).toLocaleDateString() : "—"}
                    </span>
                  </TableCell>
                  <TableCell>
                    <span className="text-xs text-slate-600">
                      {loan.issued_at ? new Date(loan.issued_at).toLocaleDateString() : "—"}
                    </span>
                  </TableCell>
                  <TableCell>
                    <span
                      className={`text-xs font-medium ${
                        loan.is_overdue ? "text-red-700 font-semibold" : "text-slate-700"
                      }`}
                    >
                      {loan.due_date ? new Date(loan.due_date).toLocaleDateString() : "—"}
                      {loan.is_overdue && " (Overdue)"}
                    </span>
                  </TableCell>
                  <TableCell align="right" onClick={(e) => e.stopPropagation()}>
                    <div className="flex items-center justify-end gap-1.5">
                      <Link to={`/loans/${loan.id}`}>
                        <Button
                          variant="secondary"
                          size="sm"
                          icon={Eye}
                          className="h-7 px-2 text-xs"
                          title="View loan details"
                        >
                          View
                        </Button>
                      </Link>

                      {/* Requested -> Issue */}
                      {loan.status === "requested" && (
                        <Button
                          variant="affirmative"
                          size="sm"
                          icon={UserCheck}
                          className="h-7 px-2 text-xs"
                          onClick={() => setIssueTarget(loan)}
                          title="Issue loan to borrower"
                        >
                          Issue
                        </Button>
                      )}

                      {/* Issued -> Return or Mark Lost */}
                      {loan.status === "issued" && (
                        <>
                          <Button
                            variant="secondary"
                            size="sm"
                            icon={RotateCcw}
                            className="h-7 px-2 text-xs text-emerald-800 border-emerald-300 hover:bg-emerald-50"
                            onClick={() => setReturnTarget(loan)}
                            title="Process equipment return"
                          >
                            Return
                          </Button>

                          <Button
                            variant="ghost"
                            size="sm"
                            icon={AlertTriangle}
                            className="h-7 px-1.5 text-xs text-slate-400 hover:text-red-700 hover:bg-red-50"
                            onClick={() => setLostTarget(loan)}
                            title="Mark equipment as lost"
                          >
                            Lost
                          </Button>
                        </>
                      )}
                    </div>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>

          {/* Pagination Controls */}
          {pagination.total_pages > 1 && (
            <div className="flex items-center justify-between px-2 py-3 border-t border-slate-200 text-xs text-slate-600">
              <span className="tabular-nums font-medium text-slate-700">
                Page {pagination.page} of {pagination.total_pages} ({pagination.total} total loans)
              </span>

              <div className="flex items-center gap-2">
                <Button
                  variant="secondary"
                  size="sm"
                  icon={ChevronLeft}
                  disabled={!pagination.has_previous || loading}
                  onClick={() => setPagination((prev) => ({ ...prev, page: prev.page - 1 }))}
                >
                  Previous
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={!pagination.has_next || loading}
                  onClick={() => setPagination((prev) => ({ ...prev, page: prev.page + 1 }))}
                >
                  <span className="flex items-center gap-1">
                    Next <ChevronRight className="h-3.5 w-3.5" />
                  </span>
                </Button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Lifecycle Action Modals */}
      <IssueLoanModal
        isOpen={Boolean(issueTarget)}
        onClose={() => setIssueTarget(null)}
        loan={issueTarget}
        onConfirm={handleIssueConfirm}
      />

      <ReturnLoanModal
        isOpen={Boolean(returnTarget)}
        onClose={() => setReturnTarget(null)}
        loan={returnTarget}
        onConfirm={handleReturnConfirm}
      />

      <MarkLostModal
        isOpen={Boolean(lostTarget)}
        onClose={() => setLostTarget(null)}
        loan={lostTarget}
        onConfirm={handleLostConfirm}
      />

      <DirectLoanModal
        isOpen={isDirectModalOpen}
        onClose={() => setIsDirectModalOpen(false)}
        availableItems={availableItems}
        borrowerSuggestions={borrowerSuggestions}
        onConfirm={handleDirectConfirm}
      />
    </div>
  );
}
