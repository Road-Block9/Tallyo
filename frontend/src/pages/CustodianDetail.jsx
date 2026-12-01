import React, { useState, useEffect, useCallback, useMemo } from "react";
import { useParams, Link, useNavigate } from "react-router-dom";
import { apiClient, ApiError } from "../api/client";
import { PageHeader } from "../components/ui/PageHeader";
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from "../components/ui/Card";
import { StatusBadge } from "../components/ui/StatusBadge";
import {
  Table,
  TableHeader,
  TableHead,
  TableBody,
  TableRow,
  TableCell,
} from "../components/ui/Table";
import { Button } from "../components/ui/Button";
import {
  ArrowLeft,
  Users,
  Package,
  Archive,
  RefreshCw,
  AlertCircle,
  Shield,
  Tag,
  ExternalLink,
} from "lucide-react";

/**
 * Custodian Detail Page (/custodians/:custodianId).
 * Displays all equipment assets assigned to a specific Librarian.
 * Adheres strictly to Technical Archive design principles:
 * - High-density operational equipment inventory table
 * - Full visibility for active and archived assets
 * - Real derived circulation availability states
 * - Direct links to catalogue asset specifications
 */
export function CustodianDetail() {
  const { custodianId } = useParams();
  const navigate = useNavigate();

  const [custodian, setCustodian] = useState(null);
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [notFound, setNotFound] = useState(false);
  const [error, setError] = useState(null);

  const fetchData = useCallback(async (isRefresh = false) => {
    if (isRefresh && items.length > 0) {
      setRefreshing(true);
    } else {
      setLoading(true);
    }
    setError(null);
    setNotFound(false);
    try {
      // Fetch custodian items and custodians list in parallel to get email metadata
      const [itemsRes, custodiansRes] = await Promise.all([
        apiClient.getCustodianItems(custodianId),
        apiClient.getCustodians(),
      ]);

      const matchedCustodian = (custodiansRes.custodians || []).find(
        (c) => String(c.id) === String(custodianId)
      );

      if (!matchedCustodian && (!itemsRes.items || itemsRes.items.length === 0)) {
        // If not found in eligible librarians list
        setNotFound(true);
        return;
      }

      setCustodian(matchedCustodian || { id: Number(custodianId), email: `Staff #${custodianId}` });
      setItems(itemsRes.items || []);
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        setNotFound(true);
      } else {
        setError(err.message || "Failed to load custodian equipment assignments.");
      }
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [custodianId, items.length]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  // Breakdown statistics for this custodian
  const stats = useMemo(() => {
    const total = items.length;
    const active = items.filter((i) => !i.is_archived).length;
    const archived = items.filter((i) => i.is_archived).length;
    const available = items.filter((i) => i.is_available && !i.is_archived).length;
    return { total, active, archived, available };
  }, [items]);

  if (notFound) {
    return (
      <div className="space-y-4 font-sans">
        <div className="flex items-center gap-2 text-xs text-slate-500">
          <Link
            to="/custodians"
            className="hover:text-slate-800 flex items-center gap-1 font-semibold"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Custodians
          </Link>
        </div>
        <Card className="p-12 text-center">
          <div className="max-w-sm mx-auto space-y-2">
            <Users className="h-8 w-8 text-slate-300 mx-auto" aria-hidden="true" />
            <h3 className="text-base font-semibold text-slate-900">
              Custodian Record Not Found
            </h3>
            <p className="text-xs text-slate-500 leading-relaxed">
              The requested custodian (ID #{custodianId}) does not exist or does not hold the Librarian role.
            </p>
            <div className="pt-2">
              <Link to="/custodians">
                <Button variant="secondary" size="sm">
                  Return to Custodians
                </Button>
              </Link>
            </div>
          </div>
        </Card>
      </div>
    );
  }

  return (
    <div className="space-y-5 font-sans">
      {/* Navigation & Refresh Header */}
      <div className="flex items-center justify-between">
        <Link
          to="/custodians"
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-600 hover:text-slate-900 transition-colors"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          <span>Back to Custodians</span>
        </Link>

        <Button
          variant="secondary"
          size="sm"
          icon={RefreshCw}
          isLoading={refreshing}
          onClick={() => fetchData(true)}
          className="h-8 px-2.5 text-xs"
        >
          Refresh
        </Button>
      </div>

      {/* Custodian Header */}
      <PageHeader
        title={custodian?.email || `Custodian #${custodianId}`}
        description="Assigned catalogue equipment, active stewardship responsibilities, and maintenance accountability."
        actions={
          <span className="text-xs font-semibold text-slate-700 bg-slate-100 border border-slate-200 px-3 py-1 rounded inline-flex items-center gap-1.5">
            <Shield className="h-3.5 w-3.5 text-slate-500" aria-hidden="true" />
            Librarian Staff
          </span>
        }
      />

      {/* Custodian Metrics Summary */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="bg-white border border-[#ECEEF4] rounded-[24px] shadow-[0_2px_10px_rgba(17,24,39,0.03)] p-3.5 flex items-center gap-3">
          <div className="h-8 w-8 rounded bg-slate-100 flex items-center justify-center text-slate-700 shrink-0">
            <Package className="h-4 w-4" aria-hidden="true" />
          </div>
          <div>
            <span className="text-[11px] font-medium text-slate-500 uppercase tracking-wider block">
              Total Assigned
            </span>
            <span className="text-lg font-bold text-slate-900 tabular-nums">
              {stats.total}
            </span>
          </div>
        </div>

        <div className="bg-white border border-[#ECEEF4] rounded-[24px] shadow-[0_2px_10px_rgba(17,24,39,0.03)] p-3.5 flex items-center gap-3">
          <div className="h-8 w-8 rounded bg-emerald-50 text-[#2457F5] border border-emerald-200 flex items-center justify-center shrink-0">
            <Package className="h-4 w-4" aria-hidden="true" />
          </div>
          <div>
            <span className="text-[11px] font-medium text-slate-500 uppercase tracking-wider block">
              Active Items
            </span>
            <span className="text-lg font-bold text-slate-900 tabular-nums">
              {stats.active}
            </span>
          </div>
        </div>

        <div className="bg-white border border-[#ECEEF4] rounded-[24px] shadow-[0_2px_10px_rgba(17,24,39,0.03)] p-3.5 flex items-center gap-3">
          <div className="h-8 w-8 rounded bg-amber-50 text-amber-700 border border-amber-200 flex items-center justify-center shrink-0">
            <Archive className="h-4 w-4" aria-hidden="true" />
          </div>
          <div>
            <span className="text-[11px] font-medium text-slate-500 uppercase tracking-wider block">
              Archived Items
            </span>
            <span className="text-lg font-bold text-slate-900 tabular-nums">
              {stats.archived}
            </span>
          </div>
        </div>

        <div className="bg-white border border-[#ECEEF4] rounded-[24px] shadow-[0_2px_10px_rgba(17,24,39,0.03)] p-3.5 flex items-center gap-3">
          <div className="h-8 w-8 rounded bg-blue-50 text-blue-700 border border-blue-200 flex items-center justify-center shrink-0">
            <Tag className="h-4 w-4" aria-hidden="true" />
          </div>
          <div>
            <span className="text-[11px] font-medium text-slate-500 uppercase tracking-wider block">
              Available to Borrow
            </span>
            <span className="text-lg font-bold text-slate-900 tabular-nums">
              {stats.available}
            </span>
          </div>
        </div>
      </div>

      {/* Equipment Assigned Table */}
      <Card>
        <CardHeader>
          <div className="flex items-center justify-between">
            <div>
              <CardTitle>Assigned Equipment Assets</CardTitle>
              <CardDescription>
                Catalogue equipment stewarded by this librarian. Archived equipment retains custodian associations.
              </CardDescription>
            </div>
            {items.length > 0 && (
              <span className="text-xs font-semibold text-slate-500 bg-slate-100 px-2.5 py-1 rounded-full border border-slate-200 tabular-nums">
                {items.length} {items.length === 1 ? "asset" : "assets"}
              </span>
            )}
          </div>
        </CardHeader>
        <CardContent>
          {loading ? (
            <div className="py-12 text-center text-xs text-slate-500">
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
                <span>Loading assigned equipment assets...</span>
              </div>
            </div>
          ) : error ? (
            <div className="py-8 text-center text-xs text-red-600">
              <p className="font-semibold mb-1">Failed to load equipment assets</p>
              <p className="text-slate-500 mb-3">{error}</p>
              <Button variant="secondary" size="sm" onClick={fetchData}>
                Retry
              </Button>
            </div>
          ) : items.length === 0 ? (
            <div className="py-12 text-center text-xs text-slate-500">
              <Package className="h-7 w-7 text-slate-300 mx-auto mb-2" aria-hidden="true" />
              <p className="font-semibold text-slate-800">No equipment assigned</p>
              <p className="mt-0.5 text-slate-500 max-w-sm mx-auto leading-relaxed">
                This librarian currently has zero catalogue equipment assignments. Assignments can be added directly from equipment detail pages.
              </p>
              <div className="pt-3">
                <Link to="/items">
                  <Button variant="secondary" size="sm">
                    Browse Equipment Catalogue
                  </Button>
                </Link>
              </div>
            </div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-24">Code</TableHead>
                  <TableHead>Equipment Title</TableHead>
                  <TableHead className="w-32">Category</TableHead>
                  <TableHead className="w-28">Availability</TableHead>
                  <TableHead className="w-28">Lifecycle</TableHead>
                  <TableHead className="w-28 text-right">Action</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {items.map((item) => (
                  <TableRow
                    key={item.id}
                    isClickable={true}
                    onClick={() => navigate(`/items/${item.id}`)}
                  >
                    <TableCell isMono={true}>
                      <span className="font-mono text-xs font-semibold text-slate-900 bg-slate-100 px-1.5 py-0.5 rounded border border-slate-200">
                        {item.code}
                      </span>
                    </TableCell>
                    <TableCell>
                      <span className="font-semibold text-slate-900 text-xs block">
                        {item.title}
                      </span>
                    </TableCell>
                    <TableCell>
                      <span className="text-slate-600 text-xs">
                        {item.category || "General"}
                      </span>
                    </TableCell>
                    <TableCell>
                      <StatusBadge
                        status={
                          item.is_archived
                            ? "archived"
                            : item.is_available
                            ? "available"
                            : "issued"
                        }
                        size="sm"
                      />
                    </TableCell>
                    <TableCell>
                      {item.is_archived ? (
                        <span className="inline-flex items-center gap-1 text-[11px] font-medium text-amber-800 bg-amber-50 border border-amber-200 px-1.5 py-0.5 rounded">
                          <Archive className="h-3 w-3" aria-hidden="true" />
                          Archived
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-800 bg-emerald-50 border border-emerald-200 px-1.5 py-0.5 rounded">
                          Active
                        </span>
                      )}
                    </TableCell>
                    <TableCell align="right">
                      <Link
                        to={`/items/${item.id}`}
                        onClick={(e) => e.stopPropagation()}
                        className="inline-flex items-center gap-1 text-xs font-semibold text-slate-700 hover:text-slate-950 underline underline-offset-2"
                      >
                        <span>View Asset</span>
                        <ExternalLink className="h-3 w-3" aria-hidden="true" />
                      </Link>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
