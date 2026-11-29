import React, { useState, useEffect } from "react";
import { Search, X, Filter } from "lucide-react";
import { Input } from "../ui/Input";
import { Button } from "../ui/Button";

const STATUS_OPTIONS = [
  { value: "", label: "All statuses" },
  { value: "requested", label: "Requested" },
  { value: "issued", label: "Issued" },
  { value: "overdue", label: "Overdue" },
  { value: "returned", label: "Returned" },
  { value: "lost", label: "Lost" },
];

/**
 * Reusable loan query filter toolbar adhering to Technical Archive design.
 * Features:
 * - 300ms debounced search input
 * - Clearable search and filters
 * - Status, equipment, and borrower filters
 * - Single-surface compact layout
 */
export function LoanFilters({
  search,
  status,
  itemId,
  borrowerId,
  onSearchChange,
  onStatusChange,
  onItemChange,
  onBorrowerChange,
  onClearFilters,
  hasActiveFilters,
  equipmentList = [],
  borrowerList = [],
  isLibrarian = false,
  totalMatching = 0,
}) {
  const [searchInput, setSearchInput] = useState(search || "");

  // Synchronize local input state with search prop (e.g. browser back/forward or clear)
  useEffect(() => {
    setSearchInput(search || "");
  }, [search]);

  // Debounce search changes by 300ms
  useEffect(() => {
    const handler = setTimeout(() => {
      if (searchInput !== (search || "")) {
        onSearchChange(searchInput.trim());
      }
    }, 300);

    return () => clearTimeout(handler);
  }, [searchInput, search, onSearchChange]);

  const handleClearSearch = () => {
    setSearchInput("");
    onSearchChange("");
  };

  return (
    <div className="bg-white rounded-lg border border-slate-200 p-3.5 space-y-3 font-sans">
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        {/* Search & Select Controls */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5 flex-1 max-w-4xl">
          {/* Search Input */}
          <div className="relative">
            <Input
              placeholder={isLibrarian ? "Search title or borrower..." : "Search equipment title..."}
              icon={Search}
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              className="h-8.5 text-xs pr-7"
              aria-label="Search loans"
            />
            {searchInput && (
              <button
                type="button"
                onClick={handleClearSearch}
                className="absolute inset-y-0 right-0 flex items-center pr-2 text-slate-400 hover:text-slate-600"
                aria-label="Clear search text"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            )}
          </div>

          {/* Status Dropdown */}
          <div>
            <select
              value={status || ""}
              onChange={(e) => onStatusChange(e.target.value)}
              className="w-full h-8.5 rounded-md border border-slate-300 bg-white px-2.5 text-xs text-slate-800 focus:border-slate-900 focus:ring-1 focus:ring-slate-900 focus:outline-none"
              aria-label="Filter loans by status"
            >
              {STATUS_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          {/* Equipment Dropdown */}
          <div>
            <select
              value={itemId || ""}
              onChange={(e) => onItemChange(e.target.value)}
              className="w-full h-8.5 rounded-md border border-slate-300 bg-white px-2.5 text-xs text-slate-800 focus:border-slate-900 focus:ring-1 focus:ring-slate-900 focus:outline-none truncate"
              aria-label="Filter loans by equipment asset"
            >
              <option value="">All equipment assets</option>
              {equipmentList.map((eq) => (
                <option key={eq.id} value={eq.id}>
                  {eq.code} — {eq.title}
                </option>
              ))}
            </select>
          </div>

          {/* Borrower Dropdown (Librarian only) */}
          {isLibrarian && (
            <div>
              <select
                value={borrowerId || ""}
                onChange={(e) => onBorrowerChange(e.target.value)}
                className="w-full h-8.5 rounded-md border border-slate-300 bg-white px-2.5 text-xs text-slate-800 focus:border-slate-900 focus:ring-1 focus:ring-slate-900 focus:outline-none truncate"
                aria-label="Filter loans by borrower"
              >
                <option value="">All borrowers</option>
                {borrowerList.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.email || `Member #${b.id}`}
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>

        {/* Status Count & Clear Action */}
        <div className="flex items-center justify-between lg:justify-end gap-3 text-xs pt-2 lg:pt-0 border-t lg:border-t-0 border-slate-100">
          <span className="tabular-nums font-medium text-slate-600">
            {totalMatching} {totalMatching === 1 ? "loan" : "loans"} found
          </span>

          {hasActiveFilters && (
            <Button
              variant="ghost"
              size="sm"
              icon={X}
              onClick={onClearFilters}
              className="text-xs text-slate-600 hover:text-slate-900 h-7 px-2"
            >
              Clear filters
            </Button>
          )}
        </div>
      </div>
    </div>
  );
}
