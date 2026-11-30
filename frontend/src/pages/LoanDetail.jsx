import React, { useState, useEffect, useCallback } from "react";
import { useParams, Link, useNavigate } from "react-router-dom";
import { apiClient, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useNotifications } from "../context/NotificationContext";
import { PageHeader } from "../components/ui/PageHeader";
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from "../components/ui/Card";
import { StatusBadge } from "../components/ui/StatusBadge";
import { Button } from "../components/ui/Button";
import {
  IssueLoanModal,
  ReturnLoanModal,
  MarkLostModal,
} from "../components/loans/LoanActionModals";
import { AuditTimeline } from "../components/loans/AuditTimeline";
import {
  ArrowLeft,
  Calendar,
  Clock,
  User,
  Hash,
  Tag,
  ShieldCheck,
  FileQuestion,
  AlertCircle,
  RefreshCw,
  UserCheck,
  RotateCcw,
  AlertTriangle,
  CheckCircle2,
  X,
  History,
} from "lucide-react";

export function LoanDetail() {
  const { loanId } = useParams();
  const { user } = useAuth();
  const { refreshOverdueCount } = useNotifications();
  const navigate = useNavigate();
  const isLibrarian = user?.role === "librarian";

  const [loan, setLoan] = useState(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [notFound, setNotFound] = useState(false);
  const [error, setError] = useState(null);
  const [notification, setNotification] = useState(null);

  // Auto-dismiss transient notifications after 6 seconds
  useEffect(() => {
    if (!notification) return;
    const timer = setTimeout(() => setNotification(null), 6000);
    return () => clearTimeout(timer);
  }, [notification]);

  // Timeline state
  const [timelineEvents, setTimelineEvents] = useState([]);
  const [timelineLoading, setTimelineLoading] = useState(false);

  // Lifecycle Modals
  const [isIssueModalOpen, setIsIssueModalOpen] = useState(false);
  const [isReturnModalOpen, setIsReturnModalOpen] = useState(false);
  const [isLostModalOpen, setIsLostModalOpen] = useState(false);

  const fetchTimeline = useCallback(async () => {
    setTimelineLoading(true);
    try {
      const data = await apiClient.getLoanTimeline(loanId);
      setTimelineEvents(data.timeline || []);
    } catch (err) {
      console.error("Failed to load loan timeline:", err);
      setTimelineEvents([]);
    } finally {
      setTimelineLoading(false);
    }
  }, [loanId]);

  const fetchLoanDetail = useCallback(async (isRefresh = false) => {
    if (isRefresh && loan) {
      setRefreshing(true);
    } else {
      setLoading(true);
    }
    setError(null);
    setNotFound(false);
    try {
      const data = await apiClient.getLoan(loanId);
      setLoan(data.loan);
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        setNotFound(true);
      } else {
        setError(err.message || "Failed to load loan record.");
      }
      if (!isRefresh) setLoan(null);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [loanId, loan]);

  useEffect(() => {
    fetchLoanDetail();
    fetchTimeline();
  }, [loanId]);

  const handleRefresh = useCallback(async (isRefresh = true) => {
    await Promise.all([fetchLoanDetail(isRefresh), fetchTimeline()]);
  }, [fetchLoanDetail, fetchTimeline]);

  // Action handlers
  const handleIssueConfirm = async (payload) => {
    const data = await apiClient.issueLoan(loan.id, payload);
    setLoan(data.loan || { ...loan, status: "issued", due_date: payload.due_date });
    await fetchTimeline();
    setNotification({
      type: "success",
      message: `Loan #${loan.id} issued successfully to ${loan.borrower?.email}.`,
    });
  };

  const handleReturnConfirm = async (payload) => {
    const data = await apiClient.returnLoan(loan.id, payload);
    setLoan(data.loan || { ...loan, status: "returned" });
    await fetchTimeline();
    refreshOverdueCount();
    setNotification({
      type: "success",
      message: `Equipment checked in and returned to active circulation.`,
    });
  };

  const handleLostConfirm = async (payload) => {
    const data = await apiClient.markLoanLost(loan.id, payload);
    setLoan(data.loan || { ...loan, status: "lost" });
    await fetchTimeline();
    refreshOverdueCount();
    setNotification({
      type: "success",
      message: `Loan #${loan.id} marked as lost and asset archived.`,
    });
  };

  if (loading) {
    return (
      <div className="space-y-4 font-sans">
        <div className="flex items-center gap-2 text-xs text-slate-500">
          <Link
            to={isLibrarian ? "/loans" : "/my-loans"}
            className="hover:text-slate-800 flex items-center gap-1"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to {isLibrarian ? "Loans Management" : "My Loans"}
          </Link>
        </div>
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
              Loading loan record #{loanId}...
            </span>
          </div>
        </Card>
      </div>
    );
  }

  if (notFound) {
    return (
      <div className="space-y-4 font-sans">
        <div className="flex items-center gap-2 text-xs text-slate-500">
          <Link
            to={isLibrarian ? "/loans" : "/my-loans"}
            className="hover:text-slate-800 flex items-center gap-1"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to {isLibrarian ? "Loans Management" : "My Loans"}
          </Link>
        </div>
        <Card className="p-12 text-center">
          <div className="max-w-md mx-auto space-y-3">
            <div className="h-10 w-10 rounded bg-slate-100 border border-slate-200 flex items-center justify-center text-slate-500 mx-auto">
              <FileQuestion className="h-5 w-5" aria-hidden="true" />
            </div>
            <h2 className="text-base font-bold text-slate-900">Loan record not found</h2>
            <p className="text-xs text-slate-500 leading-relaxed">
              Loan #{loanId} does not exist, or you do not have permission to view other borrowers' equipment loans.
            </p>
            <div className="pt-2">
              <Button
                variant="primary"
                size="sm"
                icon={ArrowLeft}
                onClick={() => navigate(isLibrarian ? "/loans" : "/my-loans")}
              >
                Return to {isLibrarian ? "Loans List" : "My Loans"}
              </Button>
            </div>
          </div>
        </Card>
      </div>
    );
  }

  if (error || !loan) {
    return (
      <div className="space-y-4 font-sans">
        <div className="flex items-center gap-2 text-xs text-slate-500">
          <Link
            to={isLibrarian ? "/loans" : "/my-loans"}
            className="hover:text-slate-800 flex items-center gap-1"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to {isLibrarian ? "Loans Management" : "My Loans"}
          </Link>
        </div>
        <div
          className="p-4 rounded-md bg-red-50 border border-red-200 text-xs text-red-800 flex items-start gap-2.5"
          role="alert"
        >
          <AlertCircle className="h-4 w-4 shrink-0 text-red-600 mt-0.5" aria-hidden="true" />
          <div className="flex-1">
            <p className="font-semibold text-red-900">Failed to load loan record</p>
            <p className="mt-0.5 text-red-700">{error}</p>
          </div>
          <Button variant="secondary" size="sm" onClick={fetchLoanDetail}>
            Retry
          </Button>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-5 font-sans">
      {/* Back Navigation & Refresh */}
      <div className="flex items-center justify-between">
        <Link
          to={isLibrarian ? "/loans" : "/my-loans"}
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-600 hover:text-slate-900 transition-colors"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          <span>Back to {isLibrarian ? "Loan Management" : "My Loans"}</span>
        </Link>

        <Button
          variant="secondary"
          size="sm"
          icon={RefreshCw}
          isLoading={refreshing}
          onClick={() => handleRefresh(true)}
          className="h-8 px-2.5 text-xs"
        >
          Refresh
        </Button>
      </div>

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

      {/* Loan Overview Header */}
      <PageHeader
        title={`Loan #${loan.id} — ${loan.item?.title || "Equipment Asset"}`}
        description={`Institutional borrowing transaction for asset ${loan.item?.code || ""}.`}
        actions={
          <div className="flex items-center gap-2.5">
            <StatusBadge
              status={loan.is_overdue ? "overdue" : loan.status}
              size="md"
            />

            {/* Librarian Lifecycle Actions */}
            {isLibrarian && (
              <>
                {loan.status === "requested" && (
                  <Button
                    variant="affirmative"
                    size="sm"
                    icon={UserCheck}
                    onClick={() => setIsIssueModalOpen(true)}
                  >
                    Issue loan
                  </Button>
                )}

                {loan.status === "issued" && (
                  <>
                    <Button
                      variant="affirmative"
                      size="sm"
                      icon={RotateCcw}
                      onClick={() => setIsReturnModalOpen(true)}
                    >
                      Return equipment
                    </Button>

                    <Button
                      variant="destructiveSecondary"
                      size="sm"
                      icon={AlertTriangle}
                      onClick={() => setIsLostModalOpen(true)}
                    >
                      Mark as lost
                    </Button>
                  </>
                )}
              </>
            )}
          </div>
        }
      />

      {/* Main Metadata Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {/* Core Loan Lifecycle Details */}
        <div className="lg:col-span-2 space-y-5">
          <Card>
            <CardHeader>
              <CardTitle>Circulation Specification</CardTitle>
              <CardDescription>
                Transaction timestamps, borrowing party, and current circulation lifecycle status.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-4 text-xs">
                <div>
                  <dt className="flex items-center gap-1.5 font-semibold text-slate-500 mb-1">
                    <User className="h-3.5 w-3.5" aria-hidden="true" />
                    Borrower
                  </dt>
                  <dd className="font-medium text-slate-900">
                    {loan.borrower?.email || `Member #${loan.borrower_id}`}
                  </dd>
                </div>

                <div>
                  <dt className="flex items-center gap-1.5 font-semibold text-slate-500 mb-1">
                    <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                    Lifecycle Status
                  </dt>
                  <dd className="capitalize font-semibold text-slate-800">
                    {loan.status} {loan.is_overdue && "(Overdue liability)"}
                  </dd>
                </div>

                <div>
                  <dt className="flex items-center gap-1.5 font-semibold text-slate-500 mb-1">
                    <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                    Requested Date
                  </dt>
                  <dd className="text-slate-700">
                    {loan.requested_at
                      ? new Date(loan.requested_at).toLocaleString()
                      : "Not recorded"}
                  </dd>
                </div>

                <div>
                  <dt className="flex items-center gap-1.5 font-semibold text-slate-500 mb-1">
                    <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                    Issued Date
                  </dt>
                  <dd className="text-slate-700">
                    {loan.issued_at
                      ? new Date(loan.issued_at).toLocaleString()
                      : "Pending fulfillment"}
                  </dd>
                </div>

                <div>
                  <dt className="flex items-center gap-1.5 font-semibold text-slate-500 mb-1">
                    <Calendar className="h-3.5 w-3.5" aria-hidden="true" />
                    Due Date
                  </dt>
                  <dd className={`font-semibold ${loan.is_overdue ? "text-red-700" : "text-slate-900"}`}>
                    {loan.due_date
                      ? `${new Date(loan.due_date).toLocaleDateString()} ${loan.is_overdue ? "(Past Due)" : ""}`
                      : "Not set"}
                  </dd>
                </div>

                {loan.returned_at && (
                  <div>
                    <dt className="flex items-center gap-1.5 font-semibold text-slate-500 mb-1">
                      <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                      Returned Date
                    </dt>
                    <dd className="text-emerald-700 font-medium">
                      {new Date(loan.returned_at).toLocaleString()}
                    </dd>
                  </div>
                )}

                {loan.lost_at && (
                  <div>
                    <dt className="flex items-center gap-1.5 font-semibold text-slate-500 mb-1">
                      <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                      Marked Lost Date
                    </dt>
                    <dd className="text-red-700 font-medium">
                      {new Date(loan.lost_at).toLocaleString()}
                    </dd>
                  </div>
                )}
              </dl>
            </CardContent>
          </Card>

          {/* Audit Timeline */}
          <Card>
            <CardHeader>
              <div className="flex items-center gap-2">
                <History className="h-4 w-4 text-slate-500" aria-hidden="true" />
                <CardTitle>Audit Event Timeline</CardTitle>
              </div>
              <CardDescription>
                Chronological immutable event ledger recording status transitions, actors, and timestamps.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <AuditTimeline
                events={timelineEvents}
                loading={timelineLoading}
                isLibrarian={isLibrarian}
              />
            </CardContent>
          </Card>
        </div>

        {/* Equipment Asset Summary Sidebar */}
        <div className="space-y-5">
          <Card>
            <CardHeader>
              <CardTitle>Equipment Asset</CardTitle>
              <CardDescription>
                Borrowed equipment specifications and catalogue link.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              <div>
                <span className="text-slate-500 block mb-0.5 font-medium">Asset Title</span>
                <span className="font-bold text-slate-900 text-sm block">
                  {loan.item?.title || "Unknown Equipment"}
                </span>
              </div>

              <div>
                <span className="text-slate-500 block mb-0.5 font-medium">Identifying Code</span>
                <span className="font-mono text-xs font-semibold text-slate-900 bg-slate-100 px-2 py-0.5 rounded border border-slate-200 inline-block">
                  {loan.item?.code || "—"}
                </span>
              </div>

              <div>
                <span className="text-slate-500 block mb-0.5 font-medium">Category</span>
                <span className="text-slate-800 font-medium">
                  {loan.item?.category || "General"}
                </span>
              </div>

              <div className="pt-2 border-t border-slate-100">
                {loan.item?.id && (
                  <Link to={`/items/${loan.item.id}`}>
                    <Button variant="secondary" size="sm" className="w-full text-xs">
                      View Catalogue Asset
                    </Button>
                  </Link>
                )}
              </div>
            </CardContent>
          </Card>
        </div>
      </div>

      {/* Lifecycle Action Modals */}
      <IssueLoanModal
        isOpen={isIssueModalOpen}
        onClose={() => setIsIssueModalOpen(false)}
        loan={loan}
        onConfirm={handleIssueConfirm}
      />

      <ReturnLoanModal
        isOpen={isReturnModalOpen}
        onClose={() => setIsReturnModalOpen(false)}
        loan={loan}
        onConfirm={handleReturnConfirm}
      />

      <MarkLostModal
        isOpen={isLostModalOpen}
        onClose={() => setIsLostModalOpen(false)}
        loan={loan}
        onConfirm={handleLostConfirm}
      />
    </div>
  );
}
