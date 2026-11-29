import React from "react";
import { Button } from "../ui/Button";
import { ChevronLeft, ChevronRight } from "lucide-react";

const PAGE_SIZE_OPTIONS = [20, 50, 100];

/**
 * Accessible, responsive pagination controls adhering to Technical Archive design.
 * Features:
 * - Previous/Next page navigation
 * - Exact displayed range (e.g. "Showing 1–20 of 42 records")
 * - Page size selector (20, 50, 100)
 * - Tabular numerals
 */
export function LoanPagination({
  page = 1,
  pageSize = 20,
  total = 0,
  totalPages = 1,
  hasNext = false,
  hasPrevious = false,
  loading = false,
  onPageChange,
  onPageSizeChange,
}) {
  if (total === 0) return null;

  const startRecord = (page - 1) * pageSize + 1;
  const endRecord = Math.min(page * pageSize, total);

  return (
    <div className="flex flex-col sm:flex-row items-center justify-between gap-3 px-3 py-3 border-t border-slate-200 text-xs text-slate-600 font-sans">
      {/* Displayed Range & Total */}
      <div className="flex flex-wrap items-center justify-between sm:justify-start w-full sm:w-auto gap-3">
        <span className="tabular-nums font-medium text-slate-700">
          Showing {startRecord}–{endRecord} of {total} records
        </span>

        {/* Page Size Selector */}
        <div className="flex items-center gap-1.5 pl-3 border-l border-slate-200">
          <label htmlFor="page-size-select" className="text-slate-500 font-normal">
            Per page:
          </label>
          <select
            id="page-size-select"
            value={pageSize}
            onChange={(e) => onPageSizeChange(Number(e.target.value))}
            disabled={loading}
            className="h-7 rounded border border-slate-300 bg-white px-2 text-xs text-slate-800 font-medium focus:border-slate-900 focus:outline-none"
            aria-label="Select rows per page"
          >
            {PAGE_SIZE_OPTIONS.map((size) => (
              <option key={size} value={size}>
                {size}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Page Navigation Buttons */}
      <div className="flex items-center justify-between sm:justify-end w-full sm:w-auto gap-2">
        <span className="tabular-nums text-slate-500 mr-1">
          Page {page} of {Math.max(1, totalPages)}
        </span>

        <Button
          variant="secondary"
          size="sm"
          icon={ChevronLeft}
          disabled={!hasPrevious || loading}
          onClick={() => onPageChange(page - 1)}
          className="h-7 px-2 text-xs"
          title="Go to previous page"
          aria-label="Previous page"
        >
          Previous
        </Button>

        <Button
          variant="secondary"
          size="sm"
          icon={ChevronRight}
          iconPosition="right"
          disabled={!hasNext || loading}
          onClick={() => onPageChange(page + 1)}
          className="h-7 px-2 text-xs"
          title="Go to next page"
          aria-label="Next page"
        >
          Next
        </Button>
      </div>
    </div>
  );
}
