import React, { useState, useEffect, useCallback } from "react";
import { Link, useNavigate } from "react-router-dom";
import { apiClient } from "../api/client";
import { PageHeader } from "../components/ui/PageHeader";
import { Card } from "../components/ui/Card";
import { Button } from "../components/ui/Button";
import { StatusBadge } from "../components/ui/StatusBadge";
import { Table, TableHeader, TableHead, TableBody, TableRow, TableCell } from "../components/ui/Table";
import { RefreshCw, Eye, AlertCircle, PackageOpen, ChevronLeft, ChevronRight } from "lucide-react";

export function MyLoans() {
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

  const fetchMyLoans = useCallback(async (page = 1) => {
    setLoading(true);
    setError(null);
    try {
      // Backend automatically scopes to current_user when role is member
      const data = await apiClient.getLoans({ page, page_size: 20 });
      setLoans(data.loans || []);
      if (data.pagination) {
        setPagination(data.pagination);
      }
    } catch (err) {
      setError(err.message || "Failed to load your equipment loans.");
      setLoans([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchMyLoans(pagination.page);
  }, [fetchMyLoans, pagination.page]);

  return (
    <div className="space-y-5 font-sans">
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
              isLoading={loading}
              onClick={() => fetchMyLoans(pagination.page)}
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
          <Button variant="secondary" size="sm" onClick={() => fetchMyLoans(pagination.page)}>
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
              Loading your borrowing history...
            </span>
          </div>
        </Card>
      ) : loans.length === 0 ? (
        <Card className="p-12 text-center">
          <div className="max-w-sm mx-auto space-y-2">
            <h3 className="text-sm font-semibold text-slate-900">No equipment borrowed yet</h3>
            <p className="text-xs text-slate-500 leading-relaxed">
              You do not have any active equipment loans or pending requests. Explore the equipment catalogue to request available items.
            </p>
            <div className="pt-2">
              <Link to="/items">
                <Button variant="affirmative" size="sm" icon={PackageOpen}>
                  Explore Equipment Catalogue
                </Button>
              </Link>
            </div>
          </div>
        </Card>
      ) : (
        <div className="space-y-4">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-24">Loan ID</TableHead>
                <TableHead className="w-36">Asset code</TableHead>
                <TableHead>Equipment title</TableHead>
                <TableHead className="w-28">Status</TableHead>
                <TableHead className="w-32">Requested</TableHead>
                <TableHead className="w-32">Issued</TableHead>
                <TableHead className="w-32">Due Date</TableHead>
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
    </div>
  );
}
