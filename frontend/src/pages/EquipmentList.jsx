import React, { useState, useEffect, useCallback, useMemo } from "react";
import { Link, useNavigate } from "react-router-dom";
import { apiClient } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { PageHeader } from "../components/ui/PageHeader";
import { Card, CardContent } from "../components/ui/Card";
import { Button } from "../components/ui/Button";
import { Input } from "../components/ui/Input";
import { StatusBadge } from "../components/ui/StatusBadge";
import { Table, TableHeader, TableHead, TableBody, TableRow, TableCell } from "../components/ui/Table";
import { Search, RefreshCw, X, AlertCircle, Eye, Archive } from "lucide-react";

export function EquipmentList() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const isLibrarian = user?.role === "librarian";

  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  // Search & Filter state
  const [searchTerm, setSearchTerm] = useState("");
  const [selectedCategory, setSelectedCategory] = useState("all");
  const [selectedAvailability, setSelectedAvailability] = useState("all");
  const [showArchived, setShowArchived] = useState(false);

  const fetchItems = useCallback(async () => {
    setLoading(true);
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
      setItems([]);
    } finally {
      setLoading(false);
    }
  }, [isLibrarian, showArchived]);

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
            )}

            <Button
              variant="secondary"
              size="sm"
              icon={RefreshCw}
              isLoading={loading}
              onClick={fetchItems}
              title="Refresh catalogue list"
              aria-label="Refresh catalogue"
            >
              Refresh
            </Button>
          </div>
        }
      />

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
            {hasActiveFilters && (
              <div className="pt-2">
                <Button variant="secondary" size="sm" onClick={clearFilters}>
                  Clear all filters
                </Button>
              </div>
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
              <TableHead className="w-20 text-right">Action</TableHead>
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
                  <Link to={`/items/${item.id}`}>
                    <Button variant="secondary" size="sm" icon={Eye} className="h-7 px-2 text-xs">
                      View
                    </Button>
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
