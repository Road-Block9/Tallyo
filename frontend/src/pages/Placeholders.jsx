import React from "react";
import { AppShell } from "../components/layout/AppShell";
import { PageHeader } from "../components/ui/PageHeader";
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from "../components/ui/Card";
import { StatusBadge } from "../components/ui/StatusBadge";
import { useAuth } from "../context/AuthContext";

export function DashboardPlaceholder() {
  const { user } = useAuth();
  return (
    <AppShell pageTitle="Operational Dashboard">
      <PageHeader
        title="Operational Dashboard"
        description="Librarian overview: equipment lending KPIs, loan status breakdowns, custodian workloads, and 8-week return trends."
      />
      <Card>
        <CardHeader>
          <div className="flex items-center justify-between">
            <CardTitle>Dashboard Module Placeholder</CardTitle>
            <StatusBadge status="available" label="Session Active" size="sm" />
          </div>
          <CardDescription>
            Authenticated as <span className="font-semibold text-slate-800">{user?.email}</span> ({user?.role}). Real-time analytics charts and KPI cards will be integrated in Batch 13.12.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <p className="text-xs text-slate-500">
            Backend APIs <code className="font-mono text-slate-800">/api/dashboard/kpis</code>, <code className="font-mono text-slate-800">/api/dashboard/breakdowns</code>, and <code className="font-mono text-slate-800">/api/dashboard/return-trends</code> are verified and ready for frontend binding.
          </p>
        </CardContent>
      </Card>
    </AppShell>
  );
}

export function EquipmentPlaceholder() {
  const { user } = useAuth();
  return (
    <AppShell pageTitle="Equipment Catalogue">
      <PageHeader
        title="Equipment Catalogue"
        description="Browse, search, and manage shared laboratory, AV, and computing equipment assets."
      />
      <Card>
        <CardHeader>
          <div className="flex items-center justify-between">
            <CardTitle>Catalogue Module Placeholder</CardTitle>
            <StatusBadge status="available" label="Session Active" size="sm" />
          </div>
          <CardDescription>
            Viewing as <span className="font-semibold text-slate-800">{user?.email}</span> ({user?.role}). Catalogue browsing, loan requests, and item management will be integrated in Batches 13.4–13.7.
          </CardDescription>
        </CardHeader>
      </Card>
    </AppShell>
  );
}

export function LoansPlaceholder() {
  return (
    <AppShell pageTitle="Equipment Loans">
      <PageHeader
        title="Equipment Loans Management"
        description="Librarian desk: review loan requests, direct walk-in issuance, returns, lost item tracking, and CSV exports."
      />
      <Card>
        <CardHeader>
          <CardTitle>Loans Management Placeholder</CardTitle>
          <CardDescription>
            Loan lifecycle operations will be integrated in Batches 13.8–13.10.
          </CardDescription>
        </CardHeader>
      </Card>
    </AppShell>
  );
}

export function CustodiansPlaceholder() {
  return (
    <AppShell pageTitle="Custodian Management">
      <PageHeader
        title="Custodian Workload & Assignments"
        description="Inspect staff stewardship allocations, active equipment responsibilities, and unassigned inventory."
      />
      <Card>
        <CardHeader>
          <CardTitle>Custodian Management Placeholder</CardTitle>
          <CardDescription>
            Custodian management interfaces will be integrated in Batch 13.11.
          </CardDescription>
        </CardHeader>
      </Card>
    </AppShell>
  );
}

export function AlertsPlaceholder() {
  return (
    <AppShell pageTitle="Overdue Alerts">
      <PageHeader
        title="Overdue Equipment Alerts"
        description="Operational alert queue for past-due equipment loans and dismissal acknowledgment."
      />
      <Card>
        <CardHeader>
          <CardTitle>Overdue Alerts Placeholder</CardTitle>
          <CardDescription>
            Overdue notification queue will be integrated in Batch 13.10.
          </CardDescription>
        </CardHeader>
      </Card>
    </AppShell>
  );
}

export function MyLoansPlaceholder() {
  const { user } = useAuth();
  return (
    <AppShell pageTitle="My Borrowed Equipment">
      <PageHeader
        title="My Borrowed Equipment"
        description="Track your active equipment loans, upcoming return due dates, and personal borrowing history."
      />
      <Card>
        <CardHeader>
          <CardTitle>Borrower Loans Placeholder</CardTitle>
          <CardDescription>
            Personal borrowing history for <span className="font-semibold text-slate-800">{user?.email}</span> will be integrated in Batch 13.9.
          </CardDescription>
        </CardHeader>
      </Card>
    </AppShell>
  );
}
