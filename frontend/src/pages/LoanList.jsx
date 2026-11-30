import React, { useState, useEffect, useCallback, useMemo, useRef } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { apiClient, ApiError } from "../api/client";
import { useNotifications } from "../context/NotificationContext";
import { PageHeader } from "../components/ui/PageHeader";
import { Card } from "../components/ui/Card";
import { Button } from "../components/ui/Button";
import { StatusBadge } from "../components/ui/StatusBadge";
import { Table, TableHeader, TableHead, TableBody, TableRow, TableCell } from "../components/ui/Table";
import { LoanFilters } from "../components/loans/LoanFilters";
import { LoanPagination } from "../components/loans/LoanPagination";
import {
  IssueLoanModal,
  ReturnLoanModal,
  MarkLostModal,
  DirectLoanModal,
} from "../components/loans/LoanActionModals";
import { BulkReturnModal } from "../components/loans/BulkReturnModal";
import {
  RefreshCw,
  Plus,
  Eye,
  AlertCircle,
  CheckCircle2,
  X,
  UserCheck,
  RotateCcw,
  AlertTriangle,
  ArrowUp,
  ArrowDown,
  ArrowUpDown,
  Download,
} from "lucide-react";

export function LoanList() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const { refreshOverdueCount } = useNotifications();

  // Extract query parameters from URL state
  const search = searchParams.get("search") || "";
  const status = searchParams.get("status") || "";
  const itemId = searchParams.get("item_id") || "";
  const borrowerId = searchParams.get("borrower_id") || "";
  const sortBy = searchParams.get("sort_by") || "requested_at";
  const sortOrder = searchParams.get("sort_order") || "desc";
  const page = parseInt(searchParams.get("page") || "1", 10) || 1;
  const pageSize = parseInt(searchParams.get("page_size") || "20", 10) || 20;

  // Local state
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
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState(null);
  const [notification, setNotification] = useState(null);

  // Auto-dismiss transient notifications after 6 seconds
  useEffect(() => {
    if (!notification) return;
    const timer = setTimeout(() => setNotification(null), 6000);
    return () => clearTimeout(timer);
  }, [notification]);

  // Filter options state
  const [equipmentList, setEquipmentList] = useState([]);
  const [knownBorrowers, setKnownBorrowers] = useState([]);

  // Lifecycle Modals state
  const [issueTarget, setIssueTarget] = useState(null);
  const [returnTarget, setReturnTarget] = useState(null);
  const [lostTarget, setLostTarget] = useState(null);
  const [isDirectModalOpen, setIsDirectModalOpen] = useState(false);
  const [availableItemsForDirect, setAvailableItemsForDirect] = useState([]);

  // CSV Export & Bulk Return state
  const [isExporting, setIsExporting] = useState(false);
  const [selectedLoanIds, setSelectedLoanIds] = useState(new Set());
  const [isBulkReturnModalOpen, setIsBulkReturnModalOpen] = useState(false);

  // Clear selection when search, filters, sorting, or pagination change
  useEffect(() => {
    setSelectedLoanIds(new Set());
  }, [search, status, itemId, borrowerId, sortBy, sortOrder, page, pageSize]);

  // Request counter to prevent stale out-of-order responses (Vercel Best Practice)
  const requestIdRef = useRef(0);

  // Update query params helper
  const updateQueryParams = useCallback((updates) => {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      Object.entries(updates).forEach(([key, val]) => {
        if (val === undefined || val === null || val === "") {
          next.delete(key);
        } else {
          next.set(key, String(val));
        }
      });
      return next;
    });
  }, [setSearchParams]);

  // Load equipment list for the filter dropdown
  useEffect(() => {
    apiClient.getItems({ include_archived: true }).then((data) => {
      setEquipmentList(data.items || []);
    }).catch(() => {
      // Non-fatal if equipment dropdown fails
    });
  }, []);

  // Fetch loans from backend
  const fetchLoans = useCallback(async (isRefresh = false) => {
    const currentReqId = ++requestIdRef.current;
    if (isRefresh && loans.length > 0) {
      setRefreshing(true);
    } else {
      setLoading(true);
    }
    setError(null);
    try {
      const params = {
        page,
        page_size: pageSize,
        sort_by: sortBy,
        sort_order: sortOrder,
      };
      if (search) params.search = search;
      if (status) params.status = status;
      if (itemId) params.item_id = itemId;
      if (borrowerId) params.borrower_id = borrowerId;

      const data = await apiClient.getLoans(params);
      if (currentReqId !== requestIdRef.current) return;

      setLoans(data.loans || []);
      if (data.pagination) {
        setPagination(data.pagination);
      }

      // Collect known borrowers from fetched loans to populate borrower filter options
      if (data.loans && data.loans.length > 0) {
        setKnownBorrowers((prev) => {
          const map = new Map(prev.map((b) => [b.id, b]));
          data.loans.forEach((l) => {
            if (l.borrower && l.borrower.id) {
              map.set(l.borrower.id, l.borrower);
            }
          });
          return Array.from(map.values());
        });
      }
    } catch (err) {
      if (currentReqId !== requestIdRef.current) return;
      setError(err.message || "Failed to load equipment loans.");
      if (!isRefresh) setLoans([]);
    } finally {
      if (currentReqId === requestIdRef.current) {
        setLoading(false);
        setRefreshing(false);
      }
    }
  }, [page, pageSize, sortBy, sortOrder, search, status, itemId, borrowerId, loans.length]);

  useEffect(() => {
    fetchLoans();
  }, [fetchLoans]);

  // Sort toggle handler
  const handleSort = (field) => {
    if (sortBy === field) {
      // Toggle sort order
      updateQueryParams({
        sort_order: sortOrder === "asc" ? "desc" : "asc",
        page: "1",
      });
    } else {
      // New field: default to desc for dates, asc for status
      updateQueryParams({
        sort_by: field,
        sort_order: field === "status" ? "asc" : "desc",
        page: "1",
      });
    }
  };

  // Render sort icon on sortable headers
  const renderSortIndicator = (field) => {
    if (sortBy !== field) {
      return <ArrowUpDown className="h-3 w-3 text-slate-400 opacity-60 ml-1 inline-block" />;
    }
    return sortOrder === "asc" ? (
      <ArrowUp className="h-3 w-3 text-slate-900 ml-1 inline-block" />
    ) : (
      <ArrowDown className="h-3 w-3 text-slate-900 ml-1 inline-block" />
    );
  };

  // Filter change handlers (all reset page to 1)
  const handleSearchChange = (val) => updateQueryParams({ search: val || undefined, page: "1" });
  const handleStatusChange = (val) => updateQueryParams({ status: val || undefined, page: "1" });
  const handleItemChange = (val) => updateQueryParams({ item_id: val || undefined, page: "1" });
  const handleBorrowerChange = (val) => updateQueryParams({ borrower_id: val || undefined, page: "1" });

  const handleClearFilters = () => {
    updateQueryParams({
      search: undefined,
      status: undefined,
      item_id: undefined,
      borrower_id: undefined,
      page: "1",
    });
  };

  const hasActiveFilters = Boolean(search || status || itemId || borrowerId);

  // Pagination handlers
  const handlePageChange = (newPage) => updateQueryParams({ page: String(newPage) });
  const handlePageSizeChange = (newPageSize) => updateQueryParams({ page_size: String(newPageSize), page: "1" });

  // Load available items for Direct Loan modal when opening
  const handleOpenDirectModal = async () => {
    try {
      const data = await apiClient.getItems({ archived: false });
      const items = (data.items || []).filter((i) => i.is_available && !i.is_archived);
      setAvailableItemsForDirect(items);
      setIsDirectModalOpen(true);
    } catch (err) {
      setNotification({
        type: "error",
        message: "Failed to load available equipment catalogue: " + err.message,
      });
    }
  };

  // Action handlers
  const handleIssueConfirm = async (payload) => {
    if (!issueTarget) return;
    await apiClient.issueLoan(issueTarget.id, payload);
    await fetchLoans(true);
    setNotification({
      type: "success",
      message: `Loan #${issueTarget.id} issued successfully to ${issueTarget.borrower?.email}.`,
    });
  };

  const handleReturnConfirm = async (payload) => {
    if (!returnTarget) return;
    await apiClient.returnLoan(returnTarget.id, payload);
    await fetchLoans(true);
    refreshOverdueCount();
    setNotification({
      type: "success",
      message: `Equipment for loan #${returnTarget.id} checked in and returned to active circulation.`,
    });
  };

  const handleLostConfirm = async (payload) => {
    if (!lostTarget) return;
    await apiClient.markLoanLost(lostTarget.id, payload);
    await fetchLoans(true);
    refreshOverdueCount();
    setNotification({
      type: "success",
      message: `Loan #${lostTarget.id} marked as lost. Asset '${lostTarget.item?.code}' automatically decommissioned/archived.`,
    });
  };

  const handleDirectConfirm = async (payload) => {
    const data = await apiClient.createDirectLoan(payload);
    await fetchLoans(true);
    setNotification({
      type: "success",
      message: `Direct walk-in loan created and issued successfully (Loan #${data.loan?.id}).`,
    });
  };

  // Eligible loans on current page (only 'issued' status, including overdue loans)
  const eligibleLoansOnPage = useMemo(() => {
    return loans.filter((l) => l.status === "issued");
  }, [loans]);

  const isAllSelected =
    eligibleLoansOnPage.length > 0 &&
    eligibleLoansOnPage.every((l) => selectedLoanIds.has(l.id));

  const isSomeSelected =
    eligibleLoansOnPage.some((l) => selectedLoanIds.has(l.id)) && !isAllSelected;

  const handleToggleSelectAll = () => {
    if (isAllSelected) {
      setSelectedLoanIds(new Set());
    } else {
      const next = new Set(selectedLoanIds);
      for (const l of eligibleLoansOnPage) {
        if (next.size >= 100) {
          setNotification({
            type: "error",
            message: "Bulk return limit reached: maximum 100 loans permitted per batch operation.",
          });
          break;
        }
        next.add(l.id);
      }
      setSelectedLoanIds(next);
    }
  };

  const handleToggleLoanSelect = (loanId) => {
    setSelectedLoanIds((prev) => {
      const next = new Set(prev);
      if (next.has(loanId)) {
        next.delete(loanId);
      } else {
        if (next.size >= 100) {
          setNotification({
            type: "error",
            message: "Bulk return limit reached: maximum 100 loans permitted per batch operation.",
          });
          return prev;
        }
        next.add(loanId);
      }
      return next;
    });
  };

  const handleExportCsv = async () => {
    if (isExporting) return;
    setIsExporting(true);
    try {
      const { blob, filename } = await apiClient.exportLoansCsv();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.setAttribute("download", filename);
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(url);
      setNotification({
        type: "success",
        message: `Successfully exported active loans spreadsheet: ${filename}.`,
      });
    } catch (err) {
      setNotification({
        type: "error",
        message: err.message || "Failed to export loans spreadsheet.",
      });
    } finally {
      setIsExporting(false);
    }
  };

  return (
    <div className="space-y-4 font-sans">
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
              icon={Download}
              isLoading={isExporting}
              onClick={handleExportCsv}
              title="Export all currently issued equipment loans to CSV spreadsheet"
            >
              Export CSV
            </Button>

            <Button
              variant="secondary"
              size="sm"
              icon={RefreshCw}
              isLoading={refreshing}
              onClick={() => fetchLoans(true)}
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
          <Button variant="secondary" size="sm" onClick={fetchLoans}>
            Retry
          </Button>
        </div>
      )}

      {/* Search & Filter Toolbar */}
      <LoanFilters
        search={search}
        status={status}
        itemId={itemId}
        borrowerId={borrowerId}
        onSearchChange={handleSearchChange}
        onStatusChange={handleStatusChange}
        onItemChange={handleItemChange}
        onBorrowerChange={handleBorrowerChange}
        onClearFilters={handleClearFilters}
        hasActiveFilters={hasActiveFilters}
        equipmentList={equipmentList}
        borrowerList={knownBorrowers}
        isLibrarian={true}
        totalMatching={pagination.total}
      />

      {/* Bulk Action Toolbar */}
      {selectedLoanIds.size > 0 && (
        <div className="bg-slate-900 text-white px-4 py-2.5 rounded-md flex flex-wrap items-center justify-between gap-3 shadow-xs">
          <div className="flex items-center gap-2 text-xs">
            <span className="font-semibold text-emerald-400">
              {selectedLoanIds.size} {selectedLoanIds.size === 1 ? "loan" : "loans"} selected
            </span>
            <span className="text-slate-400">
              (Current page selection, maximum 100 per batch)
            </span>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setSelectedLoanIds(new Set())}
              className="text-xs text-slate-300 hover:text-white px-2 py-1 rounded transition-colors"
            >
              Clear selection
            </button>
            <Button
              variant="affirmative"
              size="sm"
              icon={RotateCcw}
              onClick={() => setIsBulkReturnModalOpen(true)}
              className="text-xs h-7 px-2.5"
            >
              Return selected
            </Button>
          </div>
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
            <h3 className="text-sm font-semibold text-slate-900">
              {hasActiveFilters ? "No loans match current filters" : "No equipment loans recorded"}
            </h3>
            <p className="text-xs text-slate-500 leading-relaxed">
              {hasActiveFilters
                ? "No equipment loan records matched your search term or filter selection. Try adjusting or clearing filters."
                : "There are currently no borrowing requests or active equipment loans registered in the system."}
            </p>
            {hasActiveFilters ? (
              <div className="pt-2">
                <Button variant="secondary" size="sm" onClick={handleClearFilters}>
                  Clear all filters
                </Button>
              </div>
            ) : (
              <div className="pt-2">
                <Button variant="affirmative" size="sm" icon={Plus} onClick={handleOpenDirectModal}>
                  Issue First Loan
                </Button>
              </div>
            )}
          </div>
        </Card>
      ) : (
        <div className="space-y-0 bg-white rounded-md border border-slate-200 overflow-hidden">
          <Table bordered={false}>
            <TableHeader>
              <TableRow>
                <TableHead className="w-10 text-center">
                  <input
                    type="checkbox"
                    checked={isAllSelected}
                    ref={(el) => {
                      if (el) el.indeterminate = isSomeSelected;
                    }}
                    onChange={handleToggleSelectAll}
                    disabled={eligibleLoansOnPage.length === 0}
                    className="h-3.5 w-3.5 rounded border-slate-300 text-slate-900 focus:ring-1 focus:ring-slate-800 cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed"
                    aria-label="Select all eligible issued loans on this page"
                    title={
                      eligibleLoansOnPage.length === 0
                        ? "No eligible issued loans on this page"
                        : "Select all eligible issued loans on this page"
                    }
                  />
                </TableHead>
                <TableHead className="w-20">Loan ID</TableHead>
                <TableHead className="w-36">Equipment</TableHead>
                <TableHead>Borrower</TableHead>
                <TableHead
                  className="w-28 cursor-pointer select-none hover:text-slate-900"
                  onClick={() => handleSort("status")}
                  title="Click to sort by status"
                >
                  <span className="inline-flex items-center">
                    Status {renderSortIndicator("status")}
                  </span>
                </TableHead>
                <TableHead
                  className="w-32 cursor-pointer select-none hover:text-slate-900"
                  onClick={() => handleSort("requested_at")}
                  title="Click to sort by requested date"
                >
                  <span className="inline-flex items-center">
                    Requested {renderSortIndicator("requested_at")}
                  </span>
                </TableHead>
                <TableHead className="w-28">Issued</TableHead>
                <TableHead
                  className="w-32 cursor-pointer select-none hover:text-slate-900"
                  onClick={() => handleSort("due_date")}
                  title="Click to sort by due date"
                >
                  <span className="inline-flex items-center">
                    Due Date {renderSortIndicator("due_date")}
                  </span>
                </TableHead>
                <TableHead className="w-44 text-right">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {loans.map((loan) => (
                <TableRow
                  key={loan.id}
                  isClickable={true}
                  onClick={() => navigate(`/loans/${loan.id}`)}
                >
                  <TableCell align="center" onClick={(e) => e.stopPropagation()}>
                    {loan.status === "issued" ? (
                      <input
                        type="checkbox"
                        checked={selectedLoanIds.has(loan.id)}
                        onChange={() => handleToggleLoanSelect(loan.id)}
                        className="h-3.5 w-3.5 rounded border-slate-300 text-slate-900 focus:ring-1 focus:ring-slate-800 cursor-pointer"
                        aria-label={`Select loan #${loan.id} for bulk return`}
                      />
                    ) : (
                      <span
                        className="inline-block h-3.5 w-3.5 text-slate-300 select-none text-center leading-none"
                        title="Only active issued loans can be selected for bulk return"
                      >
                        —
                      </span>
                    )}
                  </TableCell>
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
                      <span
                        className="font-medium text-slate-800 text-xs block truncate max-w-[140px]"
                        title={loan.item?.title}
                      >
                        {loan.item?.title || "Unknown Asset"}
                      </span>
                    </div>
                  </TableCell>
                  <TableCell>
                    <span
                      className="text-xs text-slate-700 truncate block max-w-[160px]"
                      title={loan.borrower?.email}
                    >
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
          <LoanPagination
            page={pagination.page}
            pageSize={pagination.page_size}
            total={pagination.total}
            totalPages={pagination.total_pages}
            hasNext={pagination.has_next}
            hasPrevious={pagination.has_previous}
            loading={loading}
            onPageChange={handlePageChange}
            onPageSizeChange={handlePageSizeChange}
          />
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
        availableItems={availableItemsForDirect}
        borrowerSuggestions={knownBorrowers}
        onConfirm={handleDirectConfirm}
      />

      {/* Bulk Return Modal */}
      <BulkReturnModal
        isOpen={isBulkReturnModalOpen}
        onClose={() => setIsBulkReturnModalOpen(false)}
        selectedLoans={loans.filter((l) => selectedLoanIds.has(l.id))}
        onSuccess={() => {
          fetchLoans();
          refreshOverdueCount();
          setSelectedLoanIds(new Set());
          setNotification({
            type: "success",
            message: "Bulk returns processed and catalogue inventory updated.",
          });
        }}
      />
    </div>
  );
}
