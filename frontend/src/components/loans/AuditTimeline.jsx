import React from "react";
import {
  Clock,
  UserCheck,
  RotateCcw,
  AlertTriangle,
  FileText,
  User,
  Shield,
} from "lucide-react";

const EVENT_CONFIG = {
  requested: {
    label: "Loan Requested",
    description: "Borrowing request submitted to the catalogue",
    icon: Clock,
    markerStyle: "border-amber-500 bg-amber-50 text-amber-700",
    badgeStyle: "bg-amber-50 text-amber-800 border-amber-200",
  },
  issued: {
    label: "Loan Issued",
    description: "Equipment fulfilled and checked out to borrower",
    icon: UserCheck,
    markerStyle: "border-blue-600 bg-blue-50 text-blue-700",
    badgeStyle: "bg-blue-50 text-blue-800 border-blue-200",
  },
  returned: {
    label: "Equipment Returned",
    description: "Asset checked in and returned to active circulation",
    icon: RotateCcw,
    markerStyle: "border-emerald-600 bg-emerald-50 text-emerald-700",
    badgeStyle: "bg-emerald-50 text-emerald-800 border-emerald-200",
  },
  lost: {
    label: "Equipment Marked Lost",
    description: "Asset reported lost and decommissioned from inventory",
    icon: AlertTriangle,
    markerStyle: "border-red-600 bg-red-50 text-red-700",
    badgeStyle: "bg-red-50 text-red-800 border-red-200",
  },
};

/**
 * Compact, deterministic vertical audit timeline component for Tallyo loan records.
 * Adheres strictly to Technical Archive design principles:
 * - Professional operational audit log presentation
 * - Thin continuous connecting line
 * - Role-appropriate actor and notes visibility (authoritatively enforced by backend)
 * - Zero artificial animations or card nesting
 */
export function AuditTimeline({ events = [], loading = false, isLibrarian = false }) {
  if (loading) {
    return (
      <div className="py-6 text-center text-xs text-slate-500 font-sans">
        <div className="flex items-center justify-center gap-2">
          <svg
            className="animate-spin h-4 w-4 text-slate-600"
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
          <span>Loading immutable audit ledger...</span>
        </div>
      </div>
    );
  }

  if (!events || events.length === 0) {
    return (
      <div className="py-6 text-center text-xs text-slate-500 font-sans">
        <p>No audit events recorded for this loan.</p>
      </div>
    );
  }

  return (
    <div className="relative pl-6 space-y-6 font-sans py-2">
      {/* Continuous vertical connecting line */}
      <div
        className="absolute left-2.5 top-3 bottom-3 w-0.5 bg-slate-200"
        aria-hidden="true"
      />

      {events.map((event, idx) => {
        const config = EVENT_CONFIG[event.event_type] || {
          label: `Event: ${event.event_type}`,
          description: "Recorded lifecycle state change",
          icon: FileText,
          markerStyle: "border-slate-400 bg-slate-50 text-slate-700",
          badgeStyle: "bg-slate-100 text-slate-800 border-slate-200",
        };
        const IconComponent = config.icon;

        return (
          <div key={event.id || idx} className="relative flex items-start group">
            {/* Timeline node icon marker */}
            <div
              className={`absolute -left-6 mt-0.5 h-5 w-5 rounded-full border flex items-center justify-center bg-white shadow-2xs z-10 ${config.markerStyle}`}
              aria-hidden="true"
            >
              <IconComponent className="h-3 w-3" />
            </div>

            {/* Event detail block */}
            <div className="flex-1 ml-2 space-y-1">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-1 text-xs">
                <div className="flex items-center gap-2">
                  <span className="font-bold text-slate-900">{config.label}</span>
                  <span
                    className={`text-[10px] uppercase font-semibold px-1.5 py-0.5 rounded border ${config.badgeStyle}`}
                  >
                    #{event.id}
                  </span>
                </div>
                <time
                  dateTime={event.created_at}
                  className="text-slate-500 text-[11px] tabular-nums"
                >
                  {event.created_at
                    ? new Date(event.created_at).toLocaleString()
                    : "Timestamp unrecorded"}
                </time>
              </div>

              {/* Actor details */}
              <div className="flex items-center gap-1.5 text-xs text-slate-600">
                <User className="h-3 w-3 text-slate-400 shrink-0" aria-hidden="true" />
                <span>
                  Actor:{" "}
                  {isLibrarian ? (
                    <span className="font-medium text-slate-800">
                      {event.actor?.email || `User #${event.actor_id}`}
                      {event.actor?.role && (
                        <span className="text-slate-500 text-[11px] ml-1">
                          ({event.actor.role})
                        </span>
                      )}
                    </span>
                  ) : (
                    <span className="font-medium text-slate-800">
                      {event.actor?.role === "librarian" ? "Library Staff" : "Borrower"}
                    </span>
                  )}
                </span>
              </div>

              {/* Optional Librarian / Staff remarks (Librarian-only; backend redacts for Members) */}
              {event.notes && (
                <div className="mt-2 p-2.5 rounded bg-slate-50 border border-slate-200 text-xs text-slate-800 leading-relaxed">
                  <span className="font-semibold text-slate-600 block text-[11px] mb-0.5">
                    Staff remarks:
                  </span>
                  <p className="whitespace-pre-wrap font-sans text-xs">{event.notes}</p>
                </div>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
