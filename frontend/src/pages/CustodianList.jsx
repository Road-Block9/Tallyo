import React, { useState, useEffect, useCallback, useMemo } from "react";
import { Link, useNavigate } from "react-router-dom";
import { apiClient, ApiError } from "../api/client";
import { PageHeader } from "../components/ui/PageHeader";
import { Card, CardContent } from "../components/ui/Card";
import {
  Table,
  TableHeader,
  TableHead,
  TableBody,
  TableRow,
  TableCell,
} from "../components/ui/Table";
import { Button } from "../components/ui/Button";
import { Input } from "../components/ui/Input";
import {
  Users,
  Search,
  X,
  RefreshCw,
  AlertCircle,
  Package,
  Archive,
  ArrowRight,
  Shield,
} from "lucide-react";

/**
 * Custodian Management Page (/custodians).
 * Adheres strictly to Technical Archive design principles:
 * - High-density operational table of eligible staff custodians
 * - Real backend counts (total, active, archived)
 * - Lightweight client-side search by custodian email
 * - Clean 44px rows, sentence-case headers, and zero decorative avatars
 */
export function CustodianList() {
  const navigate = useNavigate();
  const [custodians, setCustodians] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState(null);
  const [searchQuery, setSearchQuery] = useState("");

  const fetchCustodians = useCallback(async (isRefresh = false) => {
    if (isRefresh && custodians.length > 0) {
      setRefreshing(true);
    } else {
      setLoading(true);
    }
    setError(null);
    try {
      const data = await apiClient.getCustodians();
      setCustodians(data.custodians || []);
    } catch (err) {
      setError(err.message || "Failed to load custodian records.");
      if (!isRefresh) setCustodians([]);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [custodians.length]);

  useEffect(() => {
    fetchCustodians();
  }, [fetchCustodians]);

  // Client-side search filtering by email
  const filteredCustodians = useMemo(() => {
    if (!searchQuery.trim()) return custodians;
    const q = searchQuery.toLowerCase().trim();
    return custodians.filter((c) => c.email.toLowerCase().includes(q));
  }, [custodians, searchQuery]);

  // Aggregate stats across all custodians
  const summary = useMemo(() => {
    const totalStaff = custodians.length;
    const totalAssigned = custodians.reduce((sum, c) => sum + (c.total_items_count || 0), 0);
    const activeAssigned = custodians.reduce((sum, c) => sum + (c.active_items_count || 0), 0);
    const archivedAssigned = custodians.reduce((sum, c) => sum + (c.archived_items_count || 0), 0);
    return { totalStaff, totalAssigned, activeAssigned, archivedAssigned };
  }, [custodians]);

  return (
    <div className="space-y-5 font-sans">
      {/* Page Header */}
      <PageHeader
        title="Custodian Management"
        actions={
          <Button
            variant="secondary"
            size="sm"
            icon={RefreshCw}
            isLoading={refreshing}
            onClick={() => fetchCustodians(true)}
            className="h-8 px-2.5 text-xs"
            title="Refresh custodian records"
          >
            Refresh
          </Button>
        }
      />

      {/* Aggregate Metrics Bar */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="bg-white border border-[#ECEEF4] rounded-[24px] shadow-[0_2px_10px_rgba(17,24,39,0.03)] p-3.5 flex flex-col justify-between">
          <span className="text-xs font-semibold text-slate-500">
            Eligible Staff
          </span>
          <div className="mt-1 flex items-baseline justify-between">
            <span className="text-xl sm:text-2xl font-bold tracking-tight text-slate-900 tabular-nums">
              {summary.totalStaff}
            </span>
            <span className="text-[11px] text-slate-500">Librarians</span>
          </div>
        </div>

        <div className="bg-white border border-[#ECEEF4] rounded-[24px] shadow-[0_2px_10px_rgba(17,24,39,0.03)] p-3.5 flex flex-col justify-between">
          <span className="text-xs font-semibold text-slate-500">
            Total Assigned
          </span>
          <div className="mt-1 flex items-baseline justify-between">
            <span className="text-xl sm:text-2xl font-bold tracking-tight text-slate-900 tabular-nums">
              {summary.totalAssigned}
            </span>
            <span className="text-[11px] text-slate-500">Stewardships</span>
          </div>
        </div>

        <div className="bg-white border border-[#ECEEF4] rounded-[24px] shadow-[0_2px_10px_rgba(17,24,39,0.03)] p-3.5 flex flex-col justify-between">
          <span className="text-xs font-semibold text-slate-500">
            Active Items
          </span>
          <div className="mt-1 flex items-baseline justify-between">
            <span className="text-xl sm:text-2xl font-bold tracking-tight text-slate-900 tabular-nums">
              {summary.activeAssigned}
            </span>
            <span className="text-[11px] text-[#2457F5] font-medium">In circulation</span>
          </div>
        </div>

        <div className="bg-white border border-[#ECEEF4] rounded-[24px] shadow-[0_2px_10px_rgba(17,24,39,0.03)] p-3.5 flex flex-col justify-between">
          <span className="text-xs font-semibold text-slate-500">
            Archived Items
          </span>
          <div className="mt-1 flex items-baseline justify-between">
            <span className="text-xl sm:text-2xl font-bold tracking-tight text-slate-900 tabular-nums">
              {summary.archivedAssigned}
            </span>
            <span className="text-[11px] text-slate-500">Retired assets</span>
          </div>
        </div>
      </div>

      {/* Search and Filters Toolbar */}
      <div className="bg-white p-3 rounded-md border border-slate-200 flex flex-wrap items-center justify-between gap-3">
        <div className="relative flex-1 min-w-[240px] max-w-md">
          <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search by custodian email..."
            className="w-full pl-8 pr-8 py-1.5 text-xs bg-[#F8F9FC] border border-[#ECEEF4] rounded text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-1 focus:ring-slate-800 focus:bg-white transition-colors"
          />
          {searchQuery && (
            <button
              type="button"
              onClick={() => setSearchQuery("")}
              className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 p-0.5 rounded"
              aria-label="Clear search"
            >
              <X className="h-3 w-3" />
            </button>
          )}
        </div>

        <div className="text-xs text-slate-500">
          Showing <span className="font-semibold text-slate-900">{filteredCustodians.length}</span> of{" "}
          <span className="font-semibold text-slate-900">{custodians.length}</span> custodians
        </div>
      </div>

      {/* Custodian Data Table */}
      {loading ? (
        <Card className="p-12 text-center">
          <div className="flex flex-col items-center justify-center gap-2.5">
            <svg
              className="animate-spin h-5 w-5 text-slate-700"
              xmlns="http://www.w3.org/2000/svg"
              fill="none"
              viewBox="0 0 24 24"
              aria-hidden="true"
            >
              <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
              <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
            </svg>
            <span className="text-xs text-slate-600 font-medium">Loading custodian records...</span>
          </div>
        </Card>
      ) : error ? (
        <div className="p-4 rounded-md bg-red-50 border border-red-200 text-xs flex items-center justify-between">
          <div className="flex items-center gap-2 text-red-900">
            <AlertCircle className="h-4 w-4 text-red-600 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </div>
          <Button variant="secondary" size="sm" onClick={fetchCustodians}>
            Retry
          </Button>
        </div>
      ) : filteredCustodians.length === 0 ? (
        <Card className="p-12 text-center">
          <div className="max-w-sm mx-auto space-y-2">
            <Users className="h-8 w-8 text-slate-300 mx-auto" aria-hidden="true" />
            <h3 className="text-sm font-semibold text-slate-900">
              {searchQuery ? "No custodians found" : "No eligible librarians found"}
            </h3>
            <p className="text-xs text-slate-500 leading-relaxed">
              {searchQuery
                ? `No staff members matched "${searchQuery}". Check the email spelling or clear the filter.`
                : "No staff members holding the Librarian role are currently registered in the database."}
            </p>
            {searchQuery && (
              <div className="pt-2">
                <Button variant="secondary" size="sm" onClick={() => setSearchQuery("")}>
                  Clear search
                </Button>
              </div>
            )}
          </div>
        </Card>
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="w-16">ID</TableHead>
              <TableHead>Custodian Email</TableHead>
              <TableHead className="w-32" align="center">Total Items</TableHead>
              <TableHead className="w-32" align="center">Active Items</TableHead>
              <TableHead className="w-32" align="center">Archived Items</TableHead>
              <TableHead className="w-40 text-right">Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {filteredCustodians.map((c) => (
              <TableRow
                key={c.id}
                isClickable={true}
                onClick={() => navigate(`/custodians/${c.id}`)}
              >
                <TableCell isMono={true}>
                  #{c.id}
                </TableCell>
                <TableCell>
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-slate-900 text-xs">
                      {c.email}
                    </span>
                    <span className="text-[10px] uppercase font-semibold text-slate-500 bg-slate-100 px-1.5 py-0.5 rounded border border-slate-200">
                      Librarian
                    </span>
                  </div>
                </TableCell>
                <TableCell align="center">
                  <span className="font-mono text-xs font-semibold text-slate-900 tabular-nums">
                    {c.total_items_count}
                  </span>
                </TableCell>
                <TableCell align="center">
                  <span className={`font-mono text-xs font-semibold tabular-nums ${
                    c.active_items_count > 0 ? "text-[#2457F5]" : "text-slate-400"
                  }`}>
                    {c.active_items_count}
                  </span>
                </TableCell>
                <TableCell align="center">
                  <span className={`font-mono text-xs font-semibold tabular-nums ${
                    c.archived_items_count > 0 ? "text-amber-700" : "text-slate-400"
                  }`}>
                    {c.archived_items_count}
                  </span>
                </TableCell>
                <TableCell align="right">
                  <Link
                    to={`/custodians/${c.id}`}
                    onClick={(e) => e.stopPropagation()}
                    className="inline-flex items-center gap-1 text-xs font-semibold text-slate-700 hover:text-slate-950 underline underline-offset-2"
                  >
                    <span>View Equipment</span>
                    <ArrowRight className="h-3 w-3" aria-hidden="true" />
                  </Link>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </div>
  );
}
