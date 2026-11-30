import React, { useState, useEffect, useCallback, useRef } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { apiClient } from "../api/client";
import { PageHeader } from "../components/ui/PageHeader";
import { Card } from "../components/ui/Card";
import { Button } from "../components/ui/Button";
import { StatusBadge } from "../components/ui/StatusBadge";
import { Table, TableHeader, TableHead, TableBody, TableRow, TableCell } from "../components/ui/Table";
import { LoanFilters } from "../components/loans/LoanFilters";
import { LoanPagination } from "../components/loans/LoanPagination";
import {
  RefreshCw,
  Eye,
  AlertCircle,
  PackageOpen,
  ArrowUp,
  ArrowDown,
  ArrowUpDown,
} from "lucide-react";

export function MyLoans() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();

  // Extract query parameters from URL state
  const search = searchParams.get("search") || "";
  const status = searchParams.get("status") || "";
  const itemId = searchParams.get("item_id") || "";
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
  const [equipmentList, setEquipmentList] = useState([]);

  // Stale response prevention ref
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

  // Load equipment list for filter options
  useEffect(() => {
    apiClient.getItems().then((data) => {
      setEquipmentList(data.items || []);
    }).catch(() => {});
  }, []);

  // Fetch loans from backend (backend automatically scopes to current member)
  const fetchMyLoans = useCallback(async (isRefresh = false) => {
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

      const data = await apiClient.getLoans(params);
      if (currentReqId !== requestIdRef.current) return;

      setLoans(data.loans || []);
      if (data.pagination) {
        setPagination(data.pagination);
      }
    } catch (err) {
      if (currentReqId !== requestIdRef.current) return;
      setError(err.message || "Failed to load your equipment loans.");
      if (!isRefresh) setLoans([]);
    } finally {
      if (currentReqId === requestIdRef.current) {
        setLoading(false);
        setRefreshing(false);
      }
    }
  }, [page, pageSize, sortBy, sortOrder, search, status, itemId, loans.length]);

  useEffect(() => {
    fetchMyLoans();
  }, [fetchMyLoans]);

  // Sort toggle handler
  const handleSort = (field) => {
    if (sortBy === field) {
      updateQueryParams({
        sort_order: sortOrder === "asc" ? "desc" : "asc",
        page: "1",
      });
    } else {
      updateQueryParams({
        sort_by: field,
        sort_order: field === "status" ? "asc" : "desc",
        page: "1",
      });
    }
  };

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

  const handleClearFilters = () => {
    updateQueryParams({
      search: undefined,
      status: undefined,
      item_id: undefined,
      page: "1",
    });
  };

  const hasActiveFilters = Boolean(search || status || itemId);

  // Pagination handlers
  const handlePageChange = (newPage) => updateQueryParams({ page: String(newPage) });
  const handlePageSizeChange = (newPageSize) => updateQueryParams({ page_size: String(newPageSize), page: "1" });

  return (
    <div className="space-y-4 font-sans">
      {/* Page Header */}
      <PageHeader
        title="My Borrowed Equipment"
        description="Track your requested loans, active equipment in your possession, due dates, and return history."
        actions={
          <div className="flex items-center gap-2.5">
            <Link to="/items">
              <Button variant="affirmative" size="sm" icon={PackageOpen}>
                Browse Catalogue
              </Button>
            </Link>

            <Button
              variant="secondary"
              size="sm"
              icon={RefreshCw}
              isLoading={refreshing}
              onClick={() => fetchMyLoans(true)}
              title="Refresh your loans list"
            >
              Refresh
            </Button>
          </div>
        }
      />

      {/* Error Alert */}
      {error && (
        <div
          className="p-4 rounded-md bg-red-50 border border-red-200 text-xs text-red-800 flex items-start gap-2.5"
          role="alert"
        >
          <AlertCircle className="h-4 w-4 shrink-0 text-red-600 mt-0.5" aria-hidden="true" />
          <div className="flex-1">
            <p className="font-semibold text-red-900">Failed to load borrowing records</p>
            <p className="mt-0.5 text-red-700">{error}</p>
          </div>
          <Button variant="secondary" size="sm" onClick={fetchMyLoans}>
            Retry
          </Button>
        </div>
      )}

      {/* Search & Filter Toolbar */}
      <LoanFilters
        search={search}
        status={status}
        itemId={itemId}
        onSearchChange={handleSearchChange}
        onStatusChange={handleStatusChange}
        onItemChange={handleItemChange}
        onClearFilters={handleClearFilters}
        hasActiveFilters={hasActiveFilters}
        equipmentList={equipmentList}
        isLibrarian={false}
        totalMatching={pagination.total}
      />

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
              Loading your borrowing history...
            </span>
          </div>
        </Card>
      ) : loans.length === 0 ? (
        <Card className="p-12 text-center">
          <div className="max-w-sm mx-auto space-y-2">
            <h3 className="text-sm font-semibold text-slate-900">
              {hasActiveFilters ? "No loans match current filters" : "No equipment borrowed yet"}
            </h3>
            <p className="text-xs text-slate-500 leading-relaxed">
              {hasActiveFilters
                ? "No borrowing records matched your search query or filter selection. Try clearing filters to see all your loans."
                : "You do not have any active equipment loans or pending requests. Explore the equipment catalogue to request available items."}
            </p>
            {hasActiveFilters ? (
              <div className="pt-2">
                <Button variant="secondary" size="sm" onClick={handleClearFilters}>
                  Clear all filters
                </Button>
              </div>
            ) : (
              <div className="pt-2">
                <Link to="/items">
                  <Button variant="affirmative" size="sm" icon={PackageOpen}>
                    Explore Equipment Catalogue
                  </Button>
                </Link>
              </div>
            )}
          </div>
        </Card>
      ) : (
        <div className="space-y-0 bg-white rounded-md border border-slate-200 overflow-hidden">
          <Table bordered={false}>
            <TableHeader>
              <TableRow>
                <TableHead className="w-24">Loan ID</TableHead>
                <TableHead className="w-36">Asset code</TableHead>
                <TableHead>Equipment title</TableHead>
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
                <TableHead className="w-20 text-right">Details</TableHead>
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
                  <TableCell isMono={true}>
                    <span className="font-mono text-xs font-semibold text-slate-900 bg-slate-100 px-1.5 py-0.5 rounded border border-slate-200">
                      {loan.item?.code || "—"}
                    </span>
                  </TableCell>
                  <TableCell>
                    <span className="font-medium text-slate-900 text-xs">
                      {loan.item?.title || "Equipment Asset"}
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
                    <Link to={`/loans/${loan.id}`}>
                      <Button
                        variant="secondary"
                        size="sm"
                        icon={Eye}
                        className="h-7 px-2 text-xs"
                      >
                        View
                      </Button>
                    </Link>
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
    </div>
  );
}
