import React, { useState, useEffect, useCallback } from "react";
import { useParams, Link, useNavigate } from "react-router-dom";
import { apiClient, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { PageHeader } from "../components/ui/PageHeader";
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from "../components/ui/Card";
import { StatusBadge } from "../components/ui/StatusBadge";
import { Button } from "../components/ui/Button";
import {
  Table,
  TableHeader,
  TableHead,
  TableBody,
  TableRow,
  TableCell,
} from "../components/ui/Table";
import { ItemFormModal } from "../components/items/ItemFormModal";
import { AssignCustodianModal } from "../components/items/AssignCustodianModal";
import { ConfirmDialog } from "../components/ui/ConfirmDialog";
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
  Pencil,
  Archive,
  RotateCcw,
  CheckCircle2,
  X,
  Send,
  History,
  UserPlus,
  UserMinus,
  Plus,
  Trash2,
} from "lucide-react";

export function EquipmentDetail() {
  const { itemId } = useParams();
  const { user } = useAuth();
  const navigate = useNavigate();
  const isLibrarian = user?.role === "librarian";

  const [item, setItem] = useState(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [notFound, setNotFound] = useState(false);
  const [error, setError] = useState(null);
  const [notification, setNotification] = useState(null);

  // Auto-dismiss transient notifications after 6 seconds
  useEffect(() => {
    if (!notification) return;
    const timer = setTimeout(() => setNotification(null), 6000);
    return () => clearTimeout(timer);
  }, [notification]);

  // Loan history state
  const [loanHistory, setLoanHistory] = useState([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState(null);

  // Administrative action modals
  const [isEditModalOpen, setIsEditModalOpen] = useState(false);
  const [isArchiveDialogOpen, setIsArchiveDialogOpen] = useState(false);
  const [isRestoreDialogOpen, setIsRestoreDialogOpen] = useState(false);
  const [isRequestDialogOpen, setIsRequestDialogOpen] = useState(false);
  const [dialogLoading, setDialogLoading] = useState(false);
  const [dialogError, setDialogError] = useState(null);

  // Custodian management state
  const [isAssignCustodianOpen, setIsAssignCustodianOpen] = useState(false);
  const [custodianToRemove, setCustodianToRemove] = useState(null);
  const [removeLoading, setRemoveLoading] = useState(false);
  const [removeError, setRemoveError] = useState(null);

  const fetchLoanHistory = useCallback(async () => {
    setHistoryLoading(true);
    setHistoryError(null);
    try {
      const data = await apiClient.getItemLoans(itemId);
      setLoanHistory(data.loans || []);
    } catch (err) {
      console.error("Failed to load equipment lending history:", err);
      setHistoryError(err.message || "Failed to load lending history.");
      setLoanHistory([]);
    } finally {
      setHistoryLoading(false);
    }
  }, [itemId]);

  const fetchItemDetail = useCallback(async (isRefresh = false) => {
    if (isRefresh && item) {
      setRefreshing(true);
    } else {
      setLoading(true);
    }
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
      if (!isRefresh) setItem(null);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [itemId, item]);

  useEffect(() => {
    fetchItemDetail();
    fetchLoanHistory();
  }, [itemId]);

  const handleRefresh = useCallback(async (isRefresh = true) => {
    await Promise.all([fetchItemDetail(isRefresh), fetchLoanHistory()]);
  }, [fetchItemDetail, fetchLoanHistory]);

  // Edit handler
  const handleEditItem = async (payload) => {
    const data = await apiClient.updateItem(item.id, payload);
    // Refresh item detail to update view while preserving any associated data
    if (data.item) {
      setItem((prev) => ({
        ...prev,
        ...data.item,
        custodians: prev?.custodians || data.item.custodians || [],
      }));
    } else {
      await fetchItemDetail();
    }
    setNotification({
      type: "success",
      message: `Equipment asset specifications updated successfully.`,
    });
  };

  // Archive handler
  const handleArchiveConfirm = async () => {
    if (!item) return;
    setDialogLoading(true);
    setDialogError(null);
    try {
      const data = await apiClient.archiveItem(item.id);
      setIsArchiveDialogOpen(false);
      if (data.item) {
        setItem((prev) => ({
          ...prev,
          ...data.item,
          is_archived: true,
          is_available: false,
          archived_at: data.item.archived_at || new Date().toISOString(),
          custodians: prev?.custodians || [],
        }));
      } else {
        await fetchItemDetail();
      }
      await fetchLoanHistory();
      setNotification({
        type: "success",
        message: `Equipment asset '${item.code}' archived successfully.`,
      });
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setDialogError(
          err.message ||
            `Cannot archive asset '${item.code}' because it has an active or pending loan.`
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
    if (!item) return;
    setDialogLoading(true);
    setDialogError(null);
    try {
      const data = await apiClient.restoreItem(item.id);
      setIsRestoreDialogOpen(false);
      if (data.item) {
        setItem((prev) => ({
          ...prev,
          ...data.item,
          is_archived: false,
          is_available: true,
          archived_at: null,
          custodians: prev?.custodians || [],
        }));
      } else {
        await fetchItemDetail();
      }
      await fetchLoanHistory();
      setNotification({
        type: "success",
        message: `Equipment asset '${item.code}' restored to active catalogue circulation.`,
      });
    } catch (err) {
      setDialogError(err.message || "Failed to restore equipment asset.");
    } finally {
      setDialogLoading(false);
    }
  };

  // Member Loan Request handler
  const handleRequestConfirm = async () => {
    if (!item) return;
    setDialogLoading(true);
    setDialogError(null);
    try {
      const data = await apiClient.requestLoan({ item_id: item.id });
      setIsRequestDialogOpen(false);
      // Backend sets item circulation unavailable
      setItem((prev) => ({
        ...prev,
        is_available: false,
      }));
      await fetchLoanHistory();
      setNotification({
        type: "success",
        message: `Loan requested successfully for '${item.title}' (${item.code}). Track your request under My Loans.`,
        actionLink: "/my-loans",
        actionText: "View My Loans",
      });
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setDialogError(
          err.message || "This equipment already has an active loan request and cannot be borrowed."
        );
      } else {
        setDialogError(err.message || "Failed to request equipment loan.");
      }
    } finally {
      setDialogLoading(false);
    }
  };

  // Custodian assignment and removal handlers
  const handleAssignCustodianConfirm = async (userId) => {
    const data = await apiClient.assignItemCustodian(item.id, userId);
    try {
      const custodiansRes = await apiClient.getItemCustodians(item.id);
      setItem((prev) => ({
        ...prev,
        custodians: custodiansRes.custodians || [],
      }));
    } catch {
      await fetchItemDetail();
    }
    setNotification({
      type: "success",
      message: `Librarian '${data.custodian?.email || "Staff"}' successfully assigned as custodian.`,
    });
  };

  const handleRemoveCustodianConfirm = async () => {
    if (!custodianToRemove || !item) return;
    setRemoveLoading(true);
    setRemoveError(null);
    try {
      await apiClient.removeItemCustodian(item.id, custodianToRemove.id);
      const removedEmail = custodianToRemove.email;
      setCustodianToRemove(null);
      try {
        const custodiansRes = await apiClient.getItemCustodians(item.id);
        setItem((prev) => ({
          ...prev,
          custodians: custodiansRes.custodians || [],
        }));
      } catch {
        await fetchItemDetail();
      }
      setNotification({
        type: "success",
        message: `Custodian '${removedEmail}' removed from '${item.code}'.`,
      });
    } catch (err) {
      setRemoveError(err.message || "Failed to remove custodian assignment.");
    } finally {
      setRemoveLoading(false);
    }
  };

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
              Item #{itemId} does not exist, has been removed, or you do not have permission to view archived inventory.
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
      {/* Back to Catalogue Navigation & Actions */}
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
          isLoading={refreshing}
          onClick={() => handleRefresh(true)}
          className="h-8 px-2.5 text-xs"
          title="Refresh equipment details and lending history"
        >
          Refresh
        </Button>
      </div>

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
            {notification.actionLink && (
              <Link
                to={notification.actionLink}
                className="ml-2 font-semibold underline text-emerald-800 hover:text-emerald-950"
              >
                {notification.actionText}
              </Link>
            )}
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

      {/* Item Overview Header */}
      <PageHeader
        title={item.title}
        description={`Registered inventory equipment asset #${item.id}`}
        actions={
          <div className="flex items-center gap-2.5">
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

            {/* Member Request Action */}
            {!isLibrarian && item.is_available && !item.is_archived && (
              <Button
                variant="affirmative"
                size="sm"
                icon={Send}
                onClick={() => {
                  setDialogError(null);
                  setIsRequestDialogOpen(true);
                }}
              >
                Request equipment
              </Button>
            )}

            {/* Librarian Administrative Actions */}
            {isLibrarian && (
              <>
                <Button
                  variant="secondary"
                  size="sm"
                  icon={Pencil}
                  onClick={() => setIsEditModalOpen(true)}
                  title="Edit asset specifications"
                >
                  Edit equipment
                </Button>

                {item.is_archived ? (
                  <Button
                    variant="affirmative"
                    size="sm"
                    icon={RotateCcw}
                    onClick={() => {
                      setDialogError(null);
                      setIsRestoreDialogOpen(true);
                    }}
                    title="Restore to active circulation"
                  >
                    Restore equipment
                  </Button>
                ) : (
                  <Button
                    variant="destructiveSecondary"
                    size="sm"
                    icon={Archive}
                    onClick={() => {
                      setDialogError(null);
                      setIsArchiveDialogOpen(true);
                    }}
                    title="Archive equipment asset"
                  >
                    Archive
                  </Button>
                )}
              </>
            )}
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
        </div>

        {/* Custodian & Administrative Sidebar Card (Librarians Only) */}
        {isLibrarian && (
          <div className="space-y-5">
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <Users className="h-4 w-4 text-slate-500" aria-hidden="true" />
                    <div>
                      <CardTitle>Assigned Custodians</CardTitle>
                      <CardDescription>
                        Librarians responsible for asset stewardship.
                      </CardDescription>
                    </div>
                  </div>
                  <Button
                    variant="secondary"
                    size="sm"
                    icon={Plus}
                    onClick={() => setIsAssignCustodianOpen(true)}
                    className="h-7 px-2 text-[11px]"
                    title="Assign another custodian"
                  >
                    Assign
                  </Button>
                </div>
              </CardHeader>
              <CardContent>
                {item.custodians && item.custodians.length > 0 ? (
                  <ul className="divide-y divide-slate-100 text-xs">
                    {item.custodians.map((custodian) => (
                      <li key={custodian.id} className="py-2.5 flex items-center justify-between gap-2">
                        <div className="min-w-0">
                          <span className="font-semibold text-slate-800 truncate block text-xs" title={custodian.email}>
                            {custodian.email}
                          </span>
                          <span className="text-[10px] text-slate-400">
                            ID #{custodian.id}
                          </span>
                        </div>
                        <div className="flex items-center gap-1.5 shrink-0">
                          <span className="text-[10px] uppercase font-semibold text-slate-500 bg-slate-100 px-1.5 py-0.5 rounded border border-slate-200">
                            Staff
                          </span>
                          <button
                            type="button"
                            onClick={() => setCustodianToRemove(custodian)}
                            className="text-slate-400 hover:text-red-600 p-1 rounded hover:bg-red-50 transition-colors"
                            title={`Remove ${custodian.email} as custodian`}
                            aria-label={`Remove custodian ${custodian.email}`}
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <div className="text-center py-5 text-xs text-slate-500 space-y-2">
                    <Users className="h-6 w-6 text-slate-300 mx-auto" aria-hidden="true" />
                    <p className="font-medium text-slate-700">No custodians assigned</p>
                    <p className="text-[11px] text-slate-500 leading-relaxed">
                      Librarians can be assigned to manage maintenance and asset stewardship.
                    </p>
                    <Button
                      variant="secondary"
                      size="sm"
                      icon={UserPlus}
                      onClick={() => setIsAssignCustodianOpen(true)}
                      className="text-xs"
                    >
                      Assign Custodian
                    </Button>
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        )}
      </div>

      {/* Equipment Lending History */}
      <Card>
        <CardHeader>
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <History className="h-4 w-4 text-slate-500" aria-hidden="true" />
              <div>
                <CardTitle>Equipment Lending History</CardTitle>
                <CardDescription>
                  {isLibrarian
                    ? "Complete historical lending ledger, active circulation, and borrower records."
                    : "Your historical borrowing records and active loans for this equipment asset."}
                </CardDescription>
              </div>
            </div>
            {loanHistory.length > 0 && (
              <span className="text-xs font-medium text-slate-500 bg-slate-100 px-2.5 py-1 rounded-full border border-slate-200 tabular-nums">
                {loanHistory.length} {loanHistory.length === 1 ? "record" : "records"}
              </span>
            )}
          </div>
        </CardHeader>
        <CardContent>
          {historyLoading ? (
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
                <span>Loading lending history...</span>
              </div>
            </div>
          ) : historyError ? (
            <div className="py-8 text-center text-xs text-red-600">
              <p className="font-semibold mb-1">Failed to load lending records</p>
              <p className="text-slate-500 mb-3">{historyError}</p>
              <Button variant="secondary" size="sm" onClick={fetchLoanHistory}>
                Retry
              </Button>
            </div>
          ) : loanHistory.length === 0 ? (
            <div className="py-10 text-center text-xs text-slate-500">
              <History className="h-6 w-6 text-slate-300 mx-auto mb-2" aria-hidden="true" />
              <p className="font-semibold text-slate-700">No lending records</p>
              <p className="mt-0.5 text-slate-500">
                {isLibrarian
                  ? "There are no historical or active loans recorded for this equipment asset."
                  : "You have not borrowed or requested this equipment asset yet."}
              </p>
            </div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-20">Loan ID</TableHead>
                  {isLibrarian && <TableHead>Borrower</TableHead>}
                  <TableHead className="w-28">Status</TableHead>
                  <TableHead className="w-32">Requested</TableHead>
                  <TableHead className="w-32">Issued</TableHead>
                  <TableHead className="w-32">Due Date</TableHead>
                  <TableHead className="w-32">Resolved</TableHead>
                  <TableHead className="w-24 text-right">Details</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {loanHistory.map((l) => {
                  const resolvedDate = l.returned_at
                    ? new Date(l.returned_at).toLocaleDateString()
                    : l.lost_at
                    ? new Date(l.lost_at).toLocaleDateString()
                    : "—";

                  return (
                    <TableRow
                      key={l.id}
                      isClickable={true}
                      onClick={() => navigate(`/loans/${l.id}`)}
                    >
                      <TableCell isMono={true}>
                        #{l.id}
                      </TableCell>
                      {isLibrarian && (
                        <TableCell>
                          <span className="font-medium text-slate-900 truncate block max-w-[200px]" title={l.borrower?.email}>
                            {l.borrower?.email || `Member #${l.borrower_id}`}
                          </span>
                        </TableCell>
                      )}
                      <TableCell>
                        <StatusBadge
                          status={l.is_overdue ? "overdue" : l.status}
                          size="sm"
                        />
                      </TableCell>
                      <TableCell align="left" className="tabular-nums text-xs">
                        {l.requested_at ? new Date(l.requested_at).toLocaleDateString() : "—"}
                      </TableCell>
                      <TableCell align="left" className="tabular-nums text-xs">
                        {l.issued_at ? new Date(l.issued_at).toLocaleDateString() : "—"}
                      </TableCell>
                      <TableCell align="left" className="tabular-nums text-xs">
                        {l.due_date ? new Date(l.due_date).toLocaleDateString() : "—"}
                      </TableCell>
                      <TableCell align="left" className="tabular-nums text-xs">
                        {resolvedDate}
                      </TableCell>
                      <TableCell align="right">
                        <Link
                          to={`/loans/${l.id}`}
                          onClick={(e) => e.stopPropagation()}
                          className="inline-flex items-center text-xs font-semibold text-slate-700 hover:text-slate-950 underline underline-offset-2"
                        >
                          View
                        </Link>
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      {/* Equipment Editing Modal */}
      <ItemFormModal
        isOpen={isEditModalOpen}
        onClose={() => setIsEditModalOpen(false)}
        onSubmit={handleEditItem}
        initialData={item}
        mode="edit"
      />

      {/* Archive Confirmation Dialog */}
      <ConfirmDialog
        isOpen={isArchiveDialogOpen}
        onClose={() => {
          if (!dialogLoading) {
            setIsArchiveDialogOpen(false);
            setDialogError(null);
          }
        }}
        onConfirm={handleArchiveConfirm}
        title="Archive Equipment Asset"
        description={`Are you sure you want to archive "${item.title}" (${item.code})?`}
        warningText="Archival removes the equipment asset from active borrower circulation while preserving historical loans, audit records, and custodian assignments. Equipment with active or requested loans cannot be archived."
        confirmText="Archive asset"
        confirmVariant="destructive"
        confirmIcon={Archive}
        isLoading={dialogLoading}
        error={dialogError}
      />

      {/* Restore Confirmation Dialog */}
      <ConfirmDialog
        isOpen={isRestoreDialogOpen}
        onClose={() => {
          if (!dialogLoading) {
            setIsRestoreDialogOpen(false);
            setDialogError(null);
          }
        }}
        onConfirm={handleRestoreConfirm}
        title="Restore Equipment Asset"
        description={`Restore "${item.title}" (${item.code}) back to active catalogue circulation?`}
        warningText="Restored equipment will immediately become discoverable and available for new borrower requests."
        confirmText="Restore asset"
        confirmVariant="affirmative"
        confirmIcon={RotateCcw}
        isLoading={dialogLoading}
        error={dialogError}
      />

      {/* Member Loan Request Confirmation Dialog */}
      <ConfirmDialog
        isOpen={isRequestDialogOpen}
        onClose={() => {
          if (!dialogLoading) {
            setIsRequestDialogOpen(false);
            setDialogError(null);
          }
        }}
        onConfirm={handleRequestConfirm}
        title="Request Equipment Loan"
        description={`Submit a borrowing request for "${item.title}" (${item.code})?`}
        warningText="Upon submission, your borrowing request will be queued for library staff fulfillment. The equipment will be reserved and hidden from new requests."
        confirmText="Submit Request"
        confirmVariant="affirmative"
        confirmIcon={Send}
        isLoading={dialogLoading}
        error={dialogError}
      />

      {/* Assign Custodian Modal */}
      <AssignCustodianModal
        isOpen={isAssignCustodianOpen}
        onClose={() => setIsAssignCustodianOpen(false)}
        item={item}
        currentCustodians={item?.custodians || []}
        onConfirm={handleAssignCustodianConfirm}
      />

      {/* Remove Custodian Confirmation Dialog */}
      <ConfirmDialog
        isOpen={Boolean(custodianToRemove)}
        onClose={() => {
          if (!removeLoading) {
            setCustodianToRemove(null);
            setRemoveError(null);
          }
        }}
        onConfirm={handleRemoveCustodianConfirm}
        title="Remove Custodian Assignment"
        description={`Remove ${custodianToRemove?.email} from the custodians of "${item?.title}" (${item?.code})?`}
        warningText="Removing a custodian deletes only the stewardship association record. The librarian user account, equipment item, and loan records remain completely unaffected."
        confirmText="Remove custodian"
        confirmVariant="destructive"
        confirmIcon={UserMinus}
        isLoading={removeLoading}
        error={removeError}
      />
    </div>
  );
}
