import React, { useState, useEffect, useMemo } from "react";
import { Modal } from "../ui/Modal";
import { Button } from "../ui/Button";
import { AlertCircle, UserCheck, Search, Users } from "lucide-react";
import { apiClient, ApiError } from "../../api/client";

/**
 * Modal dialog for assigning an eligible Librarian as custodian of an equipment asset.
 * Features:
 * - Automatically loads eligible librarians from GET /api/custodians
 * - Excludes already assigned custodians from selection list
 * - Real-time searchable librarian selection
 * - Handles duplicate assignment conflict (409) and validation errors
 * - Restrained Technical Archive presentation
 */
export function AssignCustodianModal({
  isOpen,
  onClose,
  item,
  currentCustodians = [],
  onConfirm,
}) {
  const [librarians, setLibrarians] = useState([]);
  const [selectedUserId, setSelectedUserId] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);

  // Load eligible librarians when modal opens
  useEffect(() => {
    if (isOpen) {
      setSelectedUserId("");
      setSearchQuery("");
      setError(null);
      setLoading(true);

      apiClient
        .getCustodians()
        .then((data) => {
          setLibrarians(data.custodians || []);
        })
        .catch((err) => {
          setError(err.message || "Failed to load eligible librarians.");
        })
        .finally(() => {
          setLoading(false);
        });
    }
  }, [isOpen]);

  // Set of already assigned custodian user IDs
  const currentCustodianIds = useMemo(() => {
    return new Set(currentCustodians.map((c) => Number(c.id)));
  }, [currentCustodians]);

  // Filter available librarians (eligible librarians not yet assigned to this asset)
  const availableLibrarians = useMemo(() => {
    return librarians.filter((l) => !currentCustodianIds.has(Number(l.id)));
  }, [librarians, currentCustodianIds]);

  // Filter by search query
  const filteredAvailable = useMemo(() => {
    if (!searchQuery.trim()) return availableLibrarians;
    const q = searchQuery.toLowerCase().trim();
    return availableLibrarians.filter((l) => l.email.toLowerCase().includes(q));
  }, [availableLibrarians, searchQuery]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!selectedUserId) {
      setError("Please select an eligible librarian.");
      return;
    }

    setSubmitting(true);
    setError(null);
    try {
      await onConfirm(Number(selectedUserId));
      onClose();
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setError(err.message || "This librarian is already assigned as a custodian for this asset.");
      } else {
        setError(err.message || "Failed to assign custodian.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal
      isOpen={isOpen}
      onClose={() => {
        if (!submitting) onClose();
      }}
      title="Assign Equipment Custodian"
      description={`Assign an eligible librarian to steward "${item?.title || "asset"}" (${item?.code || ""}).`}
      maxWidth="max-w-md"
    >
      <form onSubmit={handleSubmit} className="space-y-4 text-xs font-sans">
        {error && (
          <div
            className="p-3 rounded-md bg-red-50 border border-red-200 text-red-900 flex items-start gap-2"
            role="alert"
          >
            <AlertCircle className="h-4 w-4 shrink-0 text-red-600 mt-0.5" aria-hidden="true" />
            <div className="flex-1">
              <span className="font-semibold block">Assignment Error</span>
              <span className="text-red-700">{error}</span>
            </div>
          </div>
        )}

        {loading ? (
          <div className="py-8 text-center text-slate-500">
            <div className="flex flex-col items-center justify-center gap-2">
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
              <span>Loading eligible staff librarians...</span>
            </div>
          </div>
        ) : availableLibrarians.length === 0 ? (
          <div className="py-6 text-center text-slate-500 space-y-1 bg-slate-50 rounded-md border border-slate-200 p-4">
            <Users className="h-6 w-6 text-slate-400 mx-auto mb-1.5" aria-hidden="true" />
            <p className="font-semibold text-slate-800">All Eligible Staff Assigned</p>
            <p className="text-[11px] text-slate-500 leading-relaxed">
              Every registered Librarian is already assigned as a custodian for this equipment asset.
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            <div>
              <label htmlFor="librarian-search" className="block font-semibold text-slate-700 mb-1">
                Filter Staff
              </label>
              <div className="relative">
                <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
                <input
                  id="librarian-search"
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Filter by email..."
                  className="w-full pl-8 pr-3 py-1.5 text-xs bg-[#F8F9FC] border border-[#ECEEF4] rounded text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-1 focus:ring-slate-800 focus:bg-white transition-colors"
                />
              </div>
            </div>

            <div>
              <label htmlFor="custodian-select" className="block font-semibold text-slate-700 mb-1">
                Select Custodian <span className="text-red-500">*</span>
              </label>
              <select
                id="custodian-select"
                value={selectedUserId}
                onChange={(e) => setSelectedUserId(e.target.value)}
                required
                className="w-full px-3 py-2 text-xs bg-white border border-slate-200 rounded text-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-800"
              >
                <option value="">-- Choose an eligible librarian --</option>
                {filteredAvailable.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.email} (ID #{l.id} — {l.active_items_count} active items)
                  </option>
                ))}
              </select>
              {filteredAvailable.length === 0 && searchQuery && (
                <p className="mt-1 text-[11px] text-slate-500">
                  No unassigned librarians match "{searchQuery}".
                </p>
              )}
            </div>

            <div className="bg-[#F8F9FC] border border-[#ECEEF4] rounded p-2.5 text-[11px] text-slate-600">
              <span className="font-semibold text-slate-800 block mb-0.5">Informational Stewardship</span>
              Custodian assignments represent inventory stewardship and operational oversight. Custodianship does not restrict other staff from issuing or returning equipment.
            </div>
          </div>
        )}

        {/* Modal Actions */}
        <div className="flex items-center justify-end gap-2 pt-3 border-t border-slate-100">
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={onClose}
            disabled={submitting}
          >
            Cancel
          </Button>
          <Button
            type="submit"
            variant="affirmative"
            size="sm"
            icon={UserCheck}
            disabled={submitting || loading || availableLibrarians.length === 0 || !selectedUserId}
            isLoading={submitting}
          >
            Assign Custodian
          </Button>
        </div>
      </form>
    </Modal>
  );
}
