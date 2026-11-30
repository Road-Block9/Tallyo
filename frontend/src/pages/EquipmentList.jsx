import React, { useState, useEffect, useCallback, useMemo } from "react";
import { Link, useNavigate } from "react-router-dom";
import { apiClient, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { PageHeader } from "../components/ui/PageHeader";
import { Card } from "../components/ui/Card";
import { Button } from "../components/ui/Button";
import { Input } from "../components/ui/Input";
import { StatusBadge } from "../components/ui/StatusBadge";
import { Table, TableHeader, TableHead, TableBody, TableRow, TableCell } from "../components/ui/Table";
import { ItemFormModal } from "../components/items/ItemFormModal";
import { CsvImportModal } from "../components/items/CsvImportModal";
import { ConfirmDialog } from "../components/ui/ConfirmDialog";
import {
  Search,
  RefreshCw,
  X,
  AlertCircle,
  Eye,
  Archive,
  Plus,
  RotateCcw,
  CheckCircle2,
  Upload,
} from "lucide-react";

export function EquipmentList() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const isLibrarian = user?.role === "librarian";

  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState(null);
  const [notification, setNotification] = useState(null);

  // Search & Filter state
  const [searchTerm, setSearchTerm] = useState("");
  const [selectedCategory, setSelectedCategory] = useState("all");
  const [selectedAvailability, setSelectedAvailability] = useState("all");
  const [showArchived, setShowArchived] = useState(false);

  // Modal & Dialog state
  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);
  const [isImportModalOpen, setIsImportModalOpen] = useState(false);
  const [archiveTarget, setArchiveTarget] = useState(null);
  const [restoreTarget, setRestoreTarget] = useState(null);
  const [dialogLoading, setDialogLoading] = useState(false);
  const [dialogError, setDialogError] = useState(null);

  // Auto-dismiss transient notifications after 6 seconds
  useEffect(() => {
    if (!notification) return;
    const timer = setTimeout(() => setNotification(null), 6000);
    return () => clearTimeout(timer);
  }, [notification]);

  const fetchItems = useCallback(async (isRefresh = false) => {
    if (isRefresh && items.length > 0) {
      setRefreshing(true);
    } else {
      setLoading(true);
    }
    setError(null);
    try {
      const params = {};
      if (isLibrarian && showArchived) {
        params.archived = true;
      }
      const data = await apiClient.getItems(params);
      setItems(data.items || []);
    } catch (err) {
      setError(err.message || "Failed to load equipment catalogue.");
      if (!isRefresh) setItems([]);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [isLibrarian, showArchived, items.length]);

  useEffect(() => {
    fetchItems();
  }, [fetchItems]);

  // Derive unique categories from current items
  const categories = useMemo(() => {
    const cats = new Set(items.map((i) => i.category).filter(Boolean));
    return Array.from(cats).sort();
  }, [items]);

  // Client-side filtering
  const filteredItems = useMemo(() => {
    return items.filter((item) => {
      // Title or Code Search
      if (searchTerm.trim()) {
        const q = searchTerm.toLowerCase().trim();
        const matchesTitle = item.title?.toLowerCase().includes(q);
        const matchesCode = item.code?.toLowerCase().includes(q);
        if (!matchesTitle && !matchesCode) {
          return false;
        }
      }

      // Category filter
      if (selectedCategory !== "all" && item.category !== selectedCategory) {
        return false;
      }

      // Availability filter
      if (selectedAvailability === "available" && !item.is_available) {
        return false;
      }
      if (selectedAvailability === "unavailable" && item.is_available) {
        return false;
      }

      return true;
    });
  }, [items, searchTerm, selectedCategory, selectedAvailability]);

  const hasActiveFilters =
    searchTerm.trim() !== "" ||
    selectedCategory !== "all" ||
    selectedAvailability !== "all";

  const clearFilters = () => {
    setSearchTerm("");
    setSelectedCategory("all");
    setSelectedAvailability("all");
  };

  // Creation handler
  const handleCreateItem = async (payload) => {
    await apiClient.createItem(payload);
    await fetchItems(true);
    setNotification({
      type: "success",
      message: `Equipment asset '${payload.code}' (${payload.title}) registered successfully.`,
    });
  };

  // Archive handler
  const handleArchiveConfirm = async () => {
    if (!archiveTarget) return;
    setDialogLoading(true);
    setDialogError(null);
    try {
      await apiClient.archiveItem(archiveTarget.id);
      setArchiveTarget(null);
      await fetchItems(true);
      setNotification({
        type: "success",
        message: `Equipment asset '${archiveTarget.code}' archived successfully.`,
      });
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setDialogError(
          err.message ||
            `Cannot archive asset '${archiveTarget.code}' because it has an active or pending loan.`
        );
      } else {
        setDialogError(err.message || "Failed to archive equipment asset.");
      }
    } finally {
      setDialogLoading(false);
    }
  };

  // Restore handler
  const handleRestoreConfirm = async () => {
    if (!restoreTarget) return;
    setDialogLoading(true);
    setDialogError(null);
    try {
      await apiClient.restoreItem(restoreTarget.id);
      setRestoreTarget(null);
      await fetchItems(true);
      setNotification({
        type: "success",
        message: `Equipment asset '${restoreTarget.code}' restored to active catalogue.`,
      });
    } catch (err) {
      setDialogError(err.message || "Failed to restore equipment asset.");
    } finally {
      setDialogLoading(false);
    }
  };

  return (
    <div className="space-y-5 font-sans">
      {/* Page Header */}
      <PageHeader
        title={showArchived ? "Archived Equipment Assets" : "Equipment Catalogue"}
        description={
          showArchived
            ? "Decommissioned or archived equipment inventory. Archived equipment is hidden from general borrowers and cannot be checked out."
            : "Browse, search, and discover available laboratory, AV, and computing equipment."
        }
        actions={
          <div className="flex items-center gap-2.5">
            {isLibrarian && (
              <>
                <Button
                  variant="affirmative"
                  size="sm"
                  icon={Plus}
                  onClick={() => setIsCreateModalOpen(true)}
                >
                  Add equipment
                </Button>

                <Button
                  variant="secondary"
                  size="sm"
                  icon={Upload}
                  onClick={() => setIsImportModalOpen(true)}
                  title="Bulk import equipment from CSV file"
                >
                  Import CSV
                </Button>

                <Button
                  variant={showArchived ? "primary" : "secondary"}
                  size="sm"
                  icon={Archive}
                  onClick={() => {
                    setShowArchived(!showArchived);
                    clearFilters();
                  }}
                >
                  {showArchived ? "View Active Equipment" : "View Archived Assets"}
                </Button>
              </>
            )}

            <Button
              variant="secondary"
              size="sm"
              icon={RefreshCw}
              isLoading={refreshing}
              onClick={() => fetchItems(true)}
              title="Refresh catalogue list"
              aria-label="Refresh catalogue"
            >
              Refresh
            </Button>
          </div>
        }
      />

      {/* Success Notification Banner */}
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

      {/* Search & Filters Toolbar */}
      <Card className="p-4">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 flex-1 max-w-3xl">
            {/* Search Input */}
            <div className="sm:col-span-1">
              <Input
                placeholder="Search title or code..."
                icon={Search}
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                className="h-9"
                aria-label="Search equipment by title or code"
              />
            </div>

            {/* Category Dropdown */}
            <div>
              <select
                value={selectedCategory}
                onChange={(e) => setSelectedCategory(e.target.value)}
                className="w-full h-9 rounded-md border border-slate-300 bg-white px-3 text-sm text-slate-800 focus:border-slate-900 focus:ring-1 focus:ring-slate-900 focus:outline-none"
                aria-label="Filter by equipment category"
              >
                <option value="all">All categories</option>
                {categories.map((cat) => (
                  <option key={cat} value={cat}>
                    {cat}
                  </option>
                ))}
              </select>
            </div>

            {/* Availability Dropdown */}
            <div>
              <select
                value={selectedAvailability}
                onChange={(e) => setSelectedAvailability(e.target.value)}
                className="w-full h-9 rounded-md border border-slate-300 bg-white px-3 text-sm text-slate-800 focus:border-slate-900 focus:ring-1 focus:ring-slate-900 focus:outline-none"
                aria-label="Filter by availability status"
                disabled={showArchived}
              >
                <option value="all">All availability</option>
                <option value="available">Available only</option>
                <option value="unavailable">Checked out / Pending</option>
              </select>
            </div>
          </div>

          {/* Filter Status & Clear Button */}
          <div className="flex items-center justify-between lg:justify-end gap-3 text-xs text-slate-500 pt-2 lg:pt-0 border-t lg:border-t-0 border-slate-100">
            <span className="tabular-nums font-medium text-slate-700">
              Showing {filteredItems.length} of {items.length} records
            </span>

            {hasActiveFilters && (
              <Button
                variant="ghost"
                size="sm"
                icon={X}
                onClick={clearFilters}
                className="text-xs text-slate-600 hover:text-slate-900 h-8 px-2"
              >
                Clear filters
              </Button>
            )}
          </div>
        </div>
      </Card>

      {/* Error Alert */}
      {error && (
        <div
          className="p-4 rounded-md bg-red-50 border border-red-200 text-xs text-red-800 flex items-start gap-2.5"
          role="alert"
        >
          <AlertCircle className="h-4 w-4 shrink-0 text-red-600 mt-0.5" aria-hidden="true" />
          <div className="flex-1">
            <p className="font-semibold text-red-900">Unable to load equipment catalogue</p>
            <p className="mt-0.5 text-red-700">{error}</p>
          </div>
          <Button variant="secondary" size="sm" onClick={fetchItems}>
            Retry
          </Button>
        </div>
      )}

      {/* Data Table / Empty / Loading States */}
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
              Loading equipment catalogue...
            </span>
          </div>
        </Card>
      ) : filteredItems.length === 0 ? (
        <Card className="p-12 text-center">
          <div className="max-w-sm mx-auto space-y-2">
            <h3 className="text-sm font-semibold text-slate-900">
              {hasActiveFilters
                ? "No matching equipment found"
                : showArchived
                ? "No archived equipment records"
                : "Catalogue is currently empty"}
            </h3>
            <p className="text-xs text-slate-500 leading-relaxed">
              {hasActiveFilters
                ? "No equipment items matched your search query or filter selection. Try clearing filters to see all available items."
                : showArchived
                ? "There are currently no decommissioned or archived equipment assets in the registry."
                : "No equipment items have been registered in the system yet."}
            </p>
            {hasActiveFilters ? (
              <div className="pt-2">
                <Button variant="secondary" size="sm" onClick={clearFilters}>
                  Clear all filters
                </Button>
              </div>
            ) : (
              isLibrarian &&
              !showArchived && (
                <div className="pt-2">
                  <Button
                    variant="affirmative"
                    size="sm"
                    icon={Plus}
                    onClick={() => setIsCreateModalOpen(true)}
                  >
                    Add first equipment asset
                  </Button>
                </div>
              )
            )}
          </div>
        </Card>
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="w-36">Equipment code</TableHead>
              <TableHead>Title</TableHead>
              <TableHead className="w-36">Category</TableHead>
              <TableHead className="w-32">Availability</TableHead>
              {isLibrarian && <TableHead className="w-48">Custodians</TableHead>}
              <TableHead className="w-32 text-right">Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {filteredItems.map((item) => (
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
                  <span className="font-medium text-slate-900">{item.title}</span>
                </TableCell>
                <TableCell>
                  <span className="text-slate-600">{item.category}</span>
                </TableCell>
                <TableCell>
                  <StatusBadge
                    status={
                      item.is_archived
                        ? "archived"
                        : item.is_available
                        ? "available"
                        : "unavailable"
                    }
                    size="sm"
                  />
                </TableCell>
                {isLibrarian && (
                  <TableCell>
                    {item.custodians && item.custodians.length > 0 ? (
                      <span
                        className="text-xs text-slate-600 truncate block max-w-[180px]"
                        title={item.custodians.map((c) => c.email).join(", ")}
                      >
                        {item.custodians.map((c) => c.email).join(", ")}
                      </span>
                    ) : (
                      <span className="text-xs text-slate-400">—</span>
                    )}
                  </TableCell>
                )}
                <TableCell align="right" onClick={(e) => e.stopPropagation()}>
                  <div className="flex items-center justify-end gap-1.5">
                    <Link to={`/items/${item.id}`}>
                      <Button
                        variant="secondary"
                        size="sm"
                        icon={Eye}
                        className="h-7 px-2 text-xs"
                        title="View details"
                      >
                        View
                      </Button>
                    </Link>

                    {isLibrarian && (
                      item.is_archived ? (
                        <Button
                          variant="ghost"
                          size="sm"
                          icon={RotateCcw}
                          className="h-7 px-2 text-xs text-emerald-700 hover:text-emerald-800 hover:bg-emerald-50"
                          onClick={() => {
                            setDialogError(null);
                            setRestoreTarget(item);
                          }}
                          title="Restore equipment asset"
                          aria-label={`Restore asset ${item.code}`}
                        >
                          Restore
                        </Button>
                      ) : (
                        <Button
                          variant="ghost"
                          size="sm"
                          icon={Archive}
                          className="h-7 px-2 text-xs text-slate-500 hover:text-red-700 hover:bg-red-50"
                          onClick={() => {
                            setDialogError(null);
                            setArchiveTarget(item);
                          }}
                          title="Archive equipment asset"
                          aria-label={`Archive asset ${item.code}`}
                        >
                          Archive
                        </Button>
                      )
                    )}
                  </div>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}

      {/* Equipment Creation Modal */}
      <ItemFormModal
        isOpen={isCreateModalOpen}
        onClose={() => setIsCreateModalOpen(false)}
        onSubmit={handleCreateItem}
        mode="create"
      />

      {/* CSV Import Modal */}
      <CsvImportModal
        isOpen={isImportModalOpen}
        onClose={() => setIsImportModalOpen(false)}
        onSuccess={() => {
          fetchItems();
          setNotification({
            type: "success",
            message: "Equipment catalogue updated following CSV import.",
          });
        }}
      />

      {/* Archive Confirmation Dialog */}
      <ConfirmDialog
        isOpen={Boolean(archiveTarget)}
        onClose={() => {
          if (!dialogLoading) {
            setArchiveTarget(null);
            setDialogError(null);
          }
        }}
        onConfirm={handleArchiveConfirm}
        title="Archive Equipment Asset"
        description={`Are you sure you want to archive "${archiveTarget?.title}" (${archiveTarget?.code})?`}
        warningText="Archival removes the equipment asset from active borrower circulation while preserving historical loans, audit records, and custodian assignments. Equipment with active or requested loans cannot be archived."
        confirmText="Archive asset"
        confirmVariant="destructive"
        confirmIcon={Archive}
        isLoading={dialogLoading}
        error={dialogError}
      />

      {/* Restore Confirmation Dialog */}
      <ConfirmDialog
        isOpen={Boolean(restoreTarget)}
        onClose={() => {
          if (!dialogLoading) {
            setRestoreTarget(null);
            setDialogError(null);
          }
        }}
        onConfirm={handleRestoreConfirm}
        title="Restore Equipment Asset"
        description={`Restore "${restoreTarget?.title}" (${restoreTarget?.code}) back to active catalogue circulation?`}
        warningText="Restored equipment will immediately become discoverable and available for new borrower requests."
        confirmText="Restore asset"
        confirmVariant="affirmative"
        confirmIcon={RotateCcw}
        isLoading={dialogLoading}
        error={dialogError}
      />
    </div>
  );
}
