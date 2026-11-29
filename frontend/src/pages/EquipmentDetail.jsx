import React, { useState, useEffect, useCallback } from "react";
import { useParams, Link, useNavigate } from "react-router-dom";
import { apiClient, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { PageHeader } from "../components/ui/PageHeader";
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from "../components/ui/Card";
import { StatusBadge } from "../components/ui/StatusBadge";
import { Button } from "../components/ui/Button";
import {
  ArrowLeft,
  FileQuestion,
  Users,
  Calendar,
  Tag,
  Hash,
  ShieldCheck,
  AlertCircle,
  RefreshCw,
} from "lucide-react";

export function EquipmentDetail() {
  const { itemId } = useParams();
  const { user } = useAuth();
  const navigate = useNavigate();
  const isLibrarian = user?.role === "librarian";

  const [item, setItem] = useState(null);
  const [loading, setLoading] = useState(true);
  const [notFound, setNotFound] = useState(false);
  const [error, setError] = useState(null);

  const fetchItemDetail = useCallback(async () => {
    setLoading(true);
    setError(null);
    setNotFound(false);
    try {
      const data = await apiClient.getItem(itemId);
      setItem(data.item);
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        setNotFound(true);
      } else {
        setError(err.message || "Failed to load equipment details.");
      }
      setItem(null);
    } finally {
      setLoading(false);
    }
  }, [itemId]);

  useEffect(() => {
    fetchItemDetail();
  }, [fetchItemDetail]);

  // Loading state
  if (loading) {
    return (
      <div className="space-y-4 font-sans">
        <div className="flex items-center gap-2 text-xs text-slate-500">
          <Link to="/items" className="hover:text-slate-800 flex items-center gap-1">
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Catalogue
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
              Loading equipment details...
            </span>
          </div>
        </Card>
      </div>
    );
  }

  // Not Found State (404)
  if (notFound) {
    return (
      <div className="space-y-4 font-sans">
        <div className="flex items-center gap-2 text-xs text-slate-500">
          <Link to="/items" className="hover:text-slate-800 flex items-center gap-1">
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Catalogue
          </Link>
        </div>
        <Card className="p-12 text-center">
          <div className="max-w-md mx-auto space-y-3">
            <div className="h-10 w-10 rounded bg-slate-100 border border-slate-200 flex items-center justify-center text-slate-500 mx-auto">
              <FileQuestion className="h-5 w-5" aria-hidden="true" />
            </div>
            <h2 className="text-base font-bold text-slate-900">Equipment item not found</h2>
            <p className="text-xs text-slate-500 leading-relaxed">
              Item #{itemId} does not exist, has been deleted, or you do not have permission to view archived inventory.
            </p>
            <div className="pt-2">
              <Button variant="primary" size="sm" icon={ArrowLeft} onClick={() => navigate("/items")}>
                Return to Catalogue
              </Button>
            </div>
          </div>
        </Card>
      </div>
    );
  }

  // Error State
  if (error || !item) {
    return (
      <div className="space-y-4 font-sans">
        <div className="flex items-center gap-2 text-xs text-slate-500">
          <Link to="/items" className="hover:text-slate-800 flex items-center gap-1">
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Catalogue
          </Link>
        </div>
        <div
          className="p-4 rounded-md bg-red-50 border border-red-200 text-xs text-red-800 flex items-start gap-2.5"
          role="alert"
        >
          <AlertCircle className="h-4 w-4 shrink-0 text-red-600 mt-0.5" aria-hidden="true" />
          <div className="flex-1">
            <p className="font-semibold text-red-900">Failed to load equipment details</p>
            <p className="mt-0.5 text-red-700">{error}</p>
          </div>
          <Button variant="secondary" size="sm" onClick={fetchItemDetail}>
            Retry
          </Button>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-5 font-sans">
      {/* Back to Catalogue Navigation */}
      <div className="flex items-center justify-between">
        <Link
          to="/items"
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-600 hover:text-slate-900 transition-colors"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          <span>Back to Equipment Catalogue</span>
        </Link>

        <Button
          variant="secondary"
          size="sm"
          icon={RefreshCw}
          onClick={fetchItemDetail}
          className="h-8 px-2.5 text-xs"
        >
          Refresh
        </Button>
      </div>

      {/* Item Overview Header */}
      <PageHeader
        title={item.title}
        description={`Registered inventory equipment asset #${item.id}`}
        actions={
          <div className="flex items-center gap-2">
            <StatusBadge
              status={
                item.is_archived
                  ? "archived"
                  : item.is_available
                  ? "available"
                  : "unavailable"
              }
              size="md"
            />
          </div>
        }
      />

      {/* Operational Metadata Layout */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {/* Core Item Information Card */}
        <div className="lg:col-span-2 space-y-5">
          <Card>
            <CardHeader>
              <CardTitle>Asset Specification</CardTitle>
              <CardDescription>
                Primary equipment identification and classification details.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-4 text-xs">
                <div>
                  <dt className="flex items-center gap-1.5 font-semibold text-slate-500 mb-1">
                    <Hash className="h-3.5 w-3.5" aria-hidden="true" />
                    Identifying Code
                  </dt>
                  <dd>
                    <span className="font-mono text-xs font-semibold text-slate-900 bg-slate-100 px-2 py-0.5 rounded border border-slate-200 inline-block">
                      {item.code}
                    </span>
                  </dd>
                </div>

                <div>
                  <dt className="flex items-center gap-1.5 font-semibold text-slate-500 mb-1">
                    <Tag className="h-3.5 w-3.5" aria-hidden="true" />
                    Category
                  </dt>
                  <dd className="font-medium text-slate-800 text-sm">
                    {item.category || "General Equipment"}
                  </dd>
                </div>

                <div>
                  <dt className="flex items-center gap-1.5 font-semibold text-slate-500 mb-1">
                    <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                    Circulation Status
                  </dt>
                  <dd className="text-slate-700">
                    {item.is_archived
                      ? "Decommissioned / Retired from active circulation"
                      : item.is_available
                      ? "Available for new borrowing requests"
                      : "Currently checked out or under active loan"}
                  </dd>
                </div>

                {isLibrarian && (
                  <div>
                    <dt className="flex items-center gap-1.5 font-semibold text-slate-500 mb-1">
                      <Calendar className="h-3.5 w-3.5" aria-hidden="true" />
                      Lifecycle Status
                    </dt>
                    <dd className="text-slate-700">
                      {item.is_archived
                        ? `Archived (${item.archived_at ? new Date(item.archived_at).toLocaleDateString() : "Timestamp not recorded"})`
                        : "Active Inventory Asset"}
                    </dd>
                  </div>
                )}
              </dl>
            </CardContent>
          </Card>

          {/* Operational Workflow Notice */}
          <Card className="bg-slate-50 border-slate-200">
            <CardContent className="p-4 text-xs text-slate-600 space-y-1">
              <p className="font-semibold text-slate-800">
                Operational Workflows
              </p>
              <p>
                {isLibrarian
                  ? "Equipment editing, archival, custodian assignment, walk-in loan issuance, and complete audit timeline inspection will be bound to this interface in Batches 13.5, 13.8, and 13.11."
                  : "Borrowing requests and personal loan tracking for this equipment will be bound in Batch 13.6."}
              </p>
            </CardContent>
          </Card>
        </div>

        {/* Custodian & Administrative Sidebar Card (Librarians Only) */}
        {isLibrarian && (
          <div className="space-y-5">
            <Card>
              <CardHeader>
                <div className="flex items-center gap-2">
                  <Users className="h-4 w-4 text-slate-500" aria-hidden="true" />
                  <CardTitle>Assigned Custodians</CardTitle>
                </div>
                <CardDescription>
                  Librarians responsible for stewardship and maintenance.
                </CardDescription>
              </CardHeader>
              <CardContent>
                {item.custodians && item.custodians.length > 0 ? (
                  <ul className="divide-y divide-slate-100 text-xs">
                    {item.custodians.map((custodian) => (
                      <li key={custodian.id} className="py-2 flex items-center justify-between">
                        <span className="font-medium text-slate-800 truncate" title={custodian.email}>
                          {custodian.email}
                        </span>
                        <span className="text-[10px] uppercase font-semibold text-slate-400 bg-slate-100 px-1.5 py-0.5 rounded">
                          Staff
                        </span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <div className="text-center py-4 text-xs text-slate-500">
                    <p>No custodians currently assigned to this asset.</p>
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        )}
      </div>
    </div>
  );
}
