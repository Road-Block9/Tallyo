import React, { useState, useEffect, useCallback } from "react";
import { Link, useNavigate } from "react-router-dom";
import { apiClient, ApiError } from "../api/client";
import { useNotifications } from "../context/NotificationContext";
import { PageHeader } from "../components/ui/PageHeader";
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from "../components/ui/Card";
import {
  Table,
  TableHeader,
  TableHead,
  TableBody,
  TableRow,
  TableCell,
} from "../components/ui/Table";
import { Button } from "../components/ui/Button";
import { ConfirmDialog } from "../components/ui/ConfirmDialog";
import {
  AlertTriangle,
  RefreshCw,
  BellOff,
  ExternalLink,
  CheckCircle2,
  AlertCircle,
  X,
  Clock,
  ShieldAlert,
} from "lucide-react";

/**
 * Overdue Alerts Management Page (/alerts).
 * Restricted to authenticated Librarians.
 * Adheres strictly to Technical Archive design principles:
 * - High-density operational alert table
 * - Deterministic backend ordering (longest overdue first)
 * - Restrained amber and red warning treatments (anti-AI-slop)
 * - Clear distinction between alert dismissal and equipment return
 * - Live synchronization with navigation notification badge
 */
export function OverdueAlerts() {
  const navigate = useNavigate();
  const { refreshOverdueCount } = useNotifications();

  const [alerts, setAlerts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState(null);
  const [notification, setNotification] = useState(null);

  // Auto-dismiss transient notifications after 6 seconds
  useEffect(() => {
    if (!notification) return;
    const timer = setTimeout(() => setNotification(null), 6000);
    return () => clearTimeout(timer);
  }, [notification]);

  // Dismissal confirmation state
  const [alertToDismiss, setAlertToDismiss] = useState(null);
  const [dismissLoading, setDismissLoading] = useState(false);
  const [dismissError, setDismissError] = useState(null);

  const fetchAlerts = useCallback(async (isRefresh = false) => {
    if (isRefresh && alerts.length > 0) {
      setRefreshing(true);
    } else {
      setLoading(true);
    }
    setError(null);
    try {
      const data = await apiClient.getOverdueAlerts();
      setAlerts(data.alerts || []);
      // Also sync notification badge count
      refreshOverdueCount();
    } catch (err) {
      setError(err.message || "Failed to load overdue equipment alerts.");
      if (!isRefresh) setAlerts([]);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [refreshOverdueCount, alerts.length]);

  useEffect(() => {
    fetchAlerts();
  }, [fetchAlerts]);

  const handleDismissConfirm = async () => {
    if (!alertToDismiss) return;
    setDismissLoading(true);
    setDismissError(null);
    try {
      await apiClient.dismissOverdueAlert(alertToDismiss.loan_id);
      const dismissedCode = alertToDismiss.item_code || `Loan #${alertToDismiss.loan_id}`;
      // Remove alert from local list
      setAlerts((prev) => prev.filter((a) => a.loan_id !== alertToDismiss.loan_id));
      setAlertToDismiss(null);
      // Synchronize badge count
      await refreshOverdueCount();
      setNotification({
        type: "success",
        message: `Overdue alert for '${dismissedCode}' dismissed. The notification has been silenced, but the loan remains issued.`,
      });
    } catch (err) {
      setDismissError(err.message || "Failed to dismiss overdue alert.");
    } finally {
      setDismissLoading(false);
    }
  };

  return (
    <div className="space-y-5 font-sans">
      {/* Page Header */}
      <PageHeader
        title="Overdue Equipment Alerts"
        description="Active circulation alerts for equipment past scheduled return dates. Longest overdue loans listed first."
        actions={
          <Button
            variant="secondary"
            size="sm"
            icon={RefreshCw}
            isLoading={refreshing}
            onClick={() => fetchAlerts(true)}
            className="h-8 px-2.5 text-xs"
            title="Refresh overdue alerts"
          >
            Refresh
          </Button>
        }
      />

      {/* Notification Banner */}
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

      {/* Informational Guidance Note */}
      <div className="p-3 bg-amber-50/70 border border-amber-200 rounded-md text-xs text-amber-900 flex items-start gap-2.5">
        <ShieldAlert className="h-4 w-4 text-amber-700 shrink-0 mt-0.5" aria-hidden="true" />
        <div className="leading-relaxed">
          <span className="font-semibold block mb-0.5">Alert Lifecycle Guidance</span>
          Dismissing an overdue alert acknowledges the operational delay and removes the notification badge for all staff. However, dismissal does <strong>not</strong> check in or return the equipment. To return an asset, navigate to the loan details and execute the return action.
        </div>
      </div>

      {/* Main Alerts Table Card */}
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
              <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
              <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
            </svg>
            <span className="text-xs font-semibold text-slate-600">
              Loading active overdue alerts...
            </span>
          </div>
        </Card>
      ) : error ? (
        <div className="p-4 rounded-md bg-red-50 border border-red-200 text-xs flex items-center justify-between">
          <div className="flex items-center gap-2 text-red-900">
            <AlertCircle className="h-4 w-4 text-red-600 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </div>
          <Button variant="secondary" size="sm" onClick={fetchAlerts}>
            Retry
          </Button>
        </div>
      ) : alerts.length === 0 ? (
        <Card className="p-12 text-center">
          <div className="max-w-md mx-auto space-y-2">
            <CheckCircle2 className="h-8 w-8 text-emerald-600 mx-auto" aria-hidden="true" />
            <h3 className="text-sm font-semibold text-slate-900">
              No Outstanding Overdue Alerts
            </h3>
            <p className="text-xs text-slate-500 leading-relaxed">
              There are currently no active undismissed overdue equipment alerts requiring staff attention.
            </p>
            <p className="text-[11px] text-slate-500">
              Note: Equipment under previously dismissed alerts may still remain in active borrower custody. Review the loans table for complete circulation records.
            </p>
            <div className="pt-3 flex items-center justify-center gap-2">
              <Link to="/loans">
                <Button variant="secondary" size="sm">
                  View All Loans
                </Button>
              </Link>
              <Button variant="secondary" size="sm" icon={RefreshCw} onClick={fetchAlerts}>
                Refresh
              </Button>
            </div>
          </div>
        </Card>
      ) : (
        <div className="space-y-0 bg-white rounded-md border border-slate-200 overflow-hidden">
          <div className="px-4 py-2.5 bg-slate-50/80 border-b border-slate-200 flex items-center justify-between">
            <div className="flex items-center gap-2 text-xs">
              <AlertTriangle className="h-4 w-4 text-amber-600" aria-hidden="true" />
              <span className="font-semibold text-slate-800">
                {alerts.length} Active {alerts.length === 1 ? "Alert" : "Alerts"}
              </span>
            </div>
            <span className="text-[11px] text-slate-500">
              Ordered by urgency (longest overdue first)
            </span>
          </div>

          <Table bordered={false}>
            <TableHeader>
              <TableRow>
                <TableHead className="w-20">Loan</TableHead>
                <TableHead className="w-36">Equipment</TableHead>
                <TableHead>Borrower</TableHead>
                <TableHead className="w-28">Issued</TableHead>
                <TableHead className="w-28">Due Date</TableHead>
                <TableHead className="w-36">Overdue Duration</TableHead>
                <TableHead className="w-48 text-right">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {alerts.map((alert) => (
                <TableRow
                  key={alert.loan_id}
                  isClickable={true}
                  onClick={() => navigate(`/loans/${alert.loan_id}`)}
                >
                  <TableCell isMono={true}>
                    <span className="font-mono text-xs font-semibold text-slate-700">
                      #{alert.loan_id}
                    </span>
                  </TableCell>
                  <TableCell>
                    <div>
                      <span className="font-mono text-xs font-semibold text-slate-900 bg-slate-100 px-1 py-0.5 rounded border border-slate-200 inline-block mr-1">
                        {alert.item_code || "—"}
                      </span>
                      <span
                        className="font-medium text-slate-800 text-xs block truncate max-w-[140px]"
                        title={alert.item_title}
                      >
                        {alert.item_title || "Unknown Asset"}
                      </span>
                    </div>
                  </TableCell>
                  <TableCell>
                    <span
                      className="text-xs text-slate-700 truncate block max-w-[160px]"
                      title={alert.borrower_email}
                    >
                      {alert.borrower_email || `Borrower #${alert.borrower_id}`}
                    </span>
                  </TableCell>
                  <TableCell align="left" className="tabular-nums text-xs">
                    {alert.issued_at ? new Date(alert.issued_at).toLocaleDateString() : "—"}
                  </TableCell>
                  <TableCell align="left" className="tabular-nums text-xs">
                    <span className="font-semibold text-red-700">
                      {alert.due_date ? new Date(alert.due_date).toLocaleDateString() : "—"}
                    </span>
                  </TableCell>
                  <TableCell>
                    <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-red-800 bg-red-50 border border-red-200 px-2 py-0.5 rounded">
                      <Clock className="h-3 w-3 text-red-600 shrink-0" aria-hidden="true" />
                      <span>{alert.overdue_duration || `${alert.days_overdue} days overdue`}</span>
                    </span>
                  </TableCell>
                  <TableCell align="right" onClick={(e) => e.stopPropagation()}>
                    <div className="flex items-center justify-end gap-1.5">
                      <Link to={`/loans/${alert.loan_id}`}>
                        <Button
                          variant="secondary"
                          size="sm"
                          icon={ExternalLink}
                          className="h-7 px-2 text-[11px]"
                          title="View loan details and process return"
                        >
                          View
                        </Button>
                      </Link>

                      <Button
                        variant="destructiveSecondary"
                        size="sm"
                        icon={BellOff}
                        onClick={() => setAlertToDismiss(alert)}
                        className="h-7 px-2 text-[11px]"
                        title="Dismiss this overdue notification alert"
                      >
                        Dismiss
                      </Button>
                    </div>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}

      {/* Dismissal Confirmation Dialog */}
      <ConfirmDialog
        isOpen={Boolean(alertToDismiss)}
        onClose={() => {
          if (!dismissLoading) {
            setAlertToDismiss(null);
            setDismissError(null);
          }
        }}
        onConfirm={handleDismissConfirm}
        title="Dismiss Overdue Alert"
        description={`Dismiss overdue alert for Loan #${alertToDismiss?.loan_id} (${alertToDismiss?.item_code || "asset"})?`}
        warningText="Dismissing this alert will silence the notification badge and remove it from active alerts for all library staff. This will NOT mark the equipment as returned or returned to circulation. The loan remains in active 'issued' status until formally checked in."
        confirmText="Dismiss Alert"
        confirmVariant="destructive"
        confirmIcon={BellOff}
        isLoading={dismissLoading}
        error={dismissError}
      />
    </div>
  );
}
