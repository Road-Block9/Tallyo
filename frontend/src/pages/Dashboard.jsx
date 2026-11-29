import React, { useState, useEffect, useCallback, useRef } from "react";
import { Link } from "react-router-dom";
import { apiClient, ApiError } from "../api/client";
import { PageHeader } from "../components/ui/PageHeader";
import { Card, CardHeader, CardTitle, CardDescription, CardContent, KpiCard } from "../components/ui/Card";
import {
  Table,
  TableHeader,
  TableHead,
  TableBody,
  TableRow,
  TableCell,
} from "../components/ui/Table";
import { Button } from "../components/ui/Button";
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  Cell,
} from "recharts";
import {
  RefreshCw,
  AlertCircle,
  ExternalLink,
  ShieldAlert,
  Info,
  Clock,
  ArrowRight,
} from "lucide-react";

/**
 * Custom Technical Archive Tooltip for Recharts.
 * Renders high-contrast, compact metadata without drop-shadow glow.
 */
function WeeklyTrendsTooltip({ active, payload }) {
  if (active && payload && payload.length) {
    const data = payload[0].payload;
    return (
      <div className="bg-white border border-slate-200 rounded p-2.5 text-xs shadow-none">
        <p className="font-semibold text-slate-800">{data.rangeLabel}</p>
        <div className="mt-1 flex items-center justify-between gap-4">
          <span className="text-slate-500">Returns checked in:</span>
          <span className="font-mono font-bold text-emerald-700 tabular-nums">
            {data.return_count}
          </span>
        </div>
        {data.is_current_week && (
          <div className="mt-1.5 pt-1.5 border-t border-slate-100 flex items-center gap-1 text-[11px] text-amber-700">
            <Clock className="h-3 w-3 shrink-0" aria-hidden="true" />
            <span>Current partial week (in progress)</span>
          </div>
        )}
      </div>
    );
  }
  return null;
}

/**
 * Operational Dashboard Page (/dashboard).
 * Restricted to authenticated Librarians.
 * Adheres strictly to Technical Archive principles:
 * - 4 High-density KPI metric cards with tabular numerals
 * - Clean loan status distribution (Requested, Issued, Returned, Lost)
 * - 8-week equipment return trends via Recharts (UTC boundaries)
 * - Custodian stewardship distribution table with unassigned callout
 * - Parallel data fetching with independent section error recovery
 */
export function Dashboard() {
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [kpis, setKpis] = useState(null);
  const [breakdowns, setBreakdowns] = useState(null);
  const [returnTrends, setReturnTrends] = useState(null);
  const [kpisError, setKpisError] = useState(null);
  const [breakdownsError, setBreakdownsError] = useState(null);
  const [trendsError, setTrendsError] = useState(null);

  // Active flag to prevent state updates on unmounted component
  const isMountedRef = useRef(true);
  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
    };
  }, []);

  const fetchDashboardData = useCallback(async (isRefresh = false) => {
    if (isRefresh) {
      setRefreshing(true);
    } else {
      setLoading(true);
    }

    // Parallel fetch of all 3 dashboard endpoints with independent error resilience
    const [kpiRes, breakdownRes, trendsRes] = await Promise.allSettled([
      apiClient.getDashboardKpis(),
      apiClient.getDashboardBreakdowns(),
      apiClient.getDashboardReturnTrends(),
    ]);

    if (!isMountedRef.current) return;

    // Handle KPIs
    if (kpiRes.status === "fulfilled") {
      setKpis(kpiRes.value);
      setKpisError(null);
    } else {
      setKpisError(kpiRes.reason?.message || "Failed to load operational KPIs.");
    }

    // Handle Breakdowns
    if (breakdownRes.status === "fulfilled") {
      setBreakdowns(breakdownRes.value);
      setBreakdownsError(null);
    } else {
      setBreakdownsError(breakdownRes.reason?.message || "Failed to load breakdown analytics.");
    }

    // Handle Return Trends
    if (trendsRes.status === "fulfilled") {
      setReturnTrends(trendsRes.value);
      setTrendsError(null);
    } else {
      setTrendsError(trendsRes.reason?.message || "Failed to load weekly return trends.");
    }

    setLoading(false);
    setRefreshing(false);
  }, []);

  useEffect(() => {
    fetchDashboardData(false);
  }, [fetchDashboardData]);

  // Format return trends for Recharts
  const chartData = React.useMemo(() => {
    if (!returnTrends || !returnTrends.weekly_returns) return [];
    return returnTrends.weekly_returns.map((w, index) => {
      const isCurrentWeek = index === returnTrends.weekly_returns.length - 1;
      // Format short label e.g. "Oct 12" or "W8"
      const startDate = new Date(w.week_start + "T00:00:00Z");
      const shortMonth = startDate.toLocaleDateString("en-US", {
        month: "short",
        day: "numeric",
        timeZone: "UTC",
      });
      return {
        ...w,
        label: isCurrentWeek ? `${shortMonth}*` : shortMonth,
        rangeLabel: `${w.week_start} to ${w.week_end}`,
        is_current_week: isCurrentWeek,
      };
    });
  }, [returnTrends]);

  // Compute status totals for distribution bar
  const statusStats = React.useMemo(() => {
    if (!breakdowns || !breakdowns.loan_status_breakdown) {
      return { total: 0, items: [] };
    }
    const items = breakdowns.loan_status_breakdown;
    const total = items.reduce((acc, curr) => acc + (curr.count || 0), 0);
    return { total, items };
  }, [breakdowns]);

  const statusConfig = {
    requested: {
      label: "Requested",
      barColor: "bg-amber-500",
      dotColor: "bg-amber-500",
      textColor: "text-amber-900",
      bgColor: "bg-amber-50",
      borderColor: "border-amber-200",
    },
    issued: {
      label: "Issued",
      barColor: "bg-slate-800",
      dotColor: "bg-slate-800",
      textColor: "text-slate-900",
      bgColor: "bg-slate-100",
      borderColor: "border-slate-300",
    },
    returned: {
      label: "Returned",
      barColor: "bg-emerald-600",
      dotColor: "bg-emerald-600",
      textColor: "text-emerald-900",
      bgColor: "bg-emerald-50",
      borderColor: "border-emerald-200",
    },
    lost: {
      label: "Lost",
      barColor: "bg-rose-600",
      dotColor: "bg-rose-600",
      textColor: "text-rose-900",
      bgColor: "bg-rose-50",
      borderColor: "border-rose-200",
    },
  };

  return (
    <div className="space-y-6 font-sans">
      {/* Page Header */}
      <PageHeader
        title="Operational Dashboard"
        description="High-level lending metrics, circulation status distributions, 8-week return trends, and equipment custodian workloads."
        actions={
          <Button
            variant="secondary"
            size="sm"
            icon={RefreshCw}
            isLoading={refreshing}
            onClick={() => fetchDashboardData(true)}
            className="h-8 px-2.5 text-xs"
            title="Refresh dashboard metrics"
          >
            Refresh
          </Button>
        }
      />

      {/* Top Section: 4 KPI Cards */}
      <section aria-labelledby="kpi-heading">
        <h2 id="kpi-heading" className="sr-only">
          Key Performance Indicators
        </h2>
        {kpisError ? (
          <div className="p-3.5 rounded-md bg-red-50 border border-red-200 text-xs text-red-800 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <AlertCircle className="h-4 w-4 text-red-600 shrink-0" aria-hidden="true" />
              <span>Failed to load operational KPIs: {kpisError}</span>
            </div>
            <Button variant="secondary" size="sm" onClick={() => fetchDashboardData(true)}>
              Retry
            </Button>
          </div>
        ) : loading && !kpis ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {[1, 2, 3, 4].map((i) => (
              <div
                key={i}
                className="bg-white border border-slate-200 rounded-md p-4 animate-pulse h-28 flex flex-col justify-between"
              >
                <div className="h-3 bg-slate-200 rounded w-1/2"></div>
                <div className="h-8 bg-slate-200 rounded w-1/3"></div>
                <div className="h-2.5 bg-slate-100 rounded w-2/3"></div>
              </div>
            ))}
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <KpiCard
              title="Items Currently Out"
              value={kpis?.items_out ?? 0}
              helper="Active equipment on loan"
            />
            <div
              className={`bg-white border rounded-md p-4 flex flex-col justify-between ${
                (kpis?.overdue_items ?? 0) > 0
                  ? "border-amber-300 bg-amber-50/20"
                  : "border-slate-200"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-slate-500">Overdue Items</span>
                {(kpis?.overdue_items ?? 0) > 0 && (
                  <span className="text-[10px] font-semibold text-amber-800 bg-amber-100/80 px-1.5 py-0.5 rounded border border-amber-200">
                    Action required
                  </span>
                )}
              </div>
              <div className="mt-2 flex items-baseline justify-between">
                <span
                  className={`text-2xl lg:text-3xl font-bold tracking-tight tabular-nums ${
                    (kpis?.overdue_items ?? 0) > 0 ? "text-amber-700" : "text-slate-900"
                  }`}
                >
                  {kpis?.overdue_items ?? 0}
                </span>
              </div>
              <span className="text-xs text-slate-500 mt-1">
                {(kpis?.overdue_items ?? 0) > 0
                  ? "Past scheduled return date"
                  : "Zero overdue equipment loans"}
              </span>
            </div>
            <KpiCard
              title="Returns This Week"
              value={kpis?.returns_this_week ?? 0}
              helper="Mon–Sun UTC calendar week"
            />
            <KpiCard
              title="Total Items"
              value={kpis?.total_items ?? 0}
              helper="Active & archived inventory"
            />
          </div>
        )}
      </section>

      {/* Middle Section: Loan Status Distribution & Weekly Return Trends */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Loan Status Distribution */}
        <Card className="flex flex-col justify-between">
          <CardHeader className="mb-3">
            <div className="flex items-center justify-between">
              <CardTitle className="text-sm">Loan Status Distribution</CardTitle>
              <span className="text-xs font-mono font-semibold text-slate-500 tabular-nums">
                {statusStats.total} total {statusStats.total === 1 ? "loan" : "loans"}
              </span>
            </div>
            <CardDescription>
              All recorded loan circulation records by lifecycle state. Overdue equipment is included in Issued.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {breakdownsError ? (
              <div className="p-3 bg-red-50 border border-red-200 rounded text-xs text-red-800 flex items-center justify-between">
                <span>{breakdownsError}</span>
                <Button variant="secondary" size="sm" onClick={() => fetchDashboardData(true)}>
                  Retry
                </Button>
              </div>
            ) : loading && !breakdowns ? (
              <div className="space-y-3 animate-pulse">
                <div className="h-3 bg-slate-200 rounded w-full"></div>
                <div className="h-16 bg-slate-100 rounded w-full"></div>
              </div>
            ) : statusStats.total === 0 ? (
              <div className="py-8 text-center text-xs text-slate-500">
                No loan records have been created in the system yet.
              </div>
            ) : (
              <div className="space-y-3">
                {/* Segmented Distribution Bar */}
                <div
                  className="h-3 w-full rounded overflow-hidden flex bg-slate-100"
                  aria-label="Loan status proportions"
                >
                  {statusStats.items.map((st) => {
                    if (st.count === 0) return null;
                    const pct = (st.count / statusStats.total) * 100;
                    const conf = statusConfig[st.status] || { barColor: "bg-slate-400" };
                    return (
                      <div
                        key={st.status}
                        style={{ width: `${pct}%` }}
                        className={`${conf.barColor} transition-all duration-300`}
                        title={`${conf.label || st.status}: ${st.count} (${pct.toFixed(1)}%)`}
                      />
                    );
                  })}
                </div>

                {/* Status Items Breakdown Grid */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 pt-1">
                  {statusStats.items.map((st) => {
                    const conf = statusConfig[st.status] || {
                      label: st.status,
                      dotColor: "bg-slate-500",
                      textColor: "text-slate-800",
                    };
                    const pct = statusStats.total > 0 ? (st.count / statusStats.total) * 100 : 0;
                    return (
                      <div
                        key={st.status}
                        className="p-2.5 rounded bg-slate-50 border border-slate-200 flex items-center justify-between"
                      >
                        <div className="flex items-center gap-2">
                          <span
                            className={`h-2.5 w-2.5 rounded-full ${conf.dotColor} shrink-0`}
                            aria-hidden="true"
                          />
                          <span className="text-xs font-medium text-slate-700">
                            {conf.label || st.status}
                          </span>
                        </div>
                        <div className="text-right">
                          <span className="text-xs font-bold font-mono text-slate-900 tabular-nums block">
                            {st.count}
                          </span>
                          <span className="text-[10px] text-slate-500 tabular-nums">
                            {pct.toFixed(0)}%
                          </span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Weekly Return Trends */}
        <Card className="flex flex-col justify-between">
          <CardHeader className="mb-2">
            <div className="flex items-center justify-between">
              <CardTitle className="text-sm">Weekly Return Trends</CardTitle>
              <span className="text-[11px] font-medium text-slate-500">
                8 calendar weeks (UTC)
              </span>
            </div>
            <CardDescription>
              Equipment returns checked in across the last 8 weekly intervals. Current week marked with an asterisk (*).
            </CardDescription>
          </CardHeader>
          <CardContent>
            {trendsError ? (
              <div className="p-3 bg-red-50 border border-red-200 rounded text-xs text-red-800 flex items-center justify-between">
                <span>{trendsError}</span>
                <Button variant="secondary" size="sm" onClick={() => fetchDashboardData(true)}>
                  Retry
                </Button>
              </div>
            ) : loading && !returnTrends ? (
              <div className="h-44 bg-slate-100 rounded animate-pulse"></div>
            ) : chartData.length === 0 ? (
              <div className="py-8 text-center text-xs text-slate-500">
                No weekly return data available.
              </div>
            ) : (
              <div className="h-48 w-full pt-2">
                {/* Accessible screen reader summary of weekly return data */}
                <div className="sr-only">
                  <table aria-label="Weekly Equipment Return Trends Data">
                    <caption>Weekly equipment check-in counts for the last 8 calendar weeks</caption>
                    <thead>
                      <tr>
                        <th scope="col">Week Range</th>
                        <th scope="col">Returns</th>
                      </tr>
                    </thead>
                    <tbody>
                      {chartData.map((week) => (
                        <tr key={week.week_start}>
                          <td>{week.rangeLabel}</td>
                          <td>{week.return_count} returns</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <ResponsiveContainer width="100%" height="100%" aria-hidden="true">
                  <BarChart
                    data={chartData}
                    margin={{ top: 8, right: 8, left: -22, bottom: 0 }}
                  >
                    <XAxis
                      dataKey="label"
                      tick={{ fontSize: 10, fill: "#64748b" }}
                      axisLine={{ stroke: "#e2e8f0" }}
                      tickLine={false}
                    />
                    <YAxis
                      allowDecimals={false}
                      tick={{ fontSize: 10, fill: "#64748b" }}
                      axisLine={false}
                      tickLine={false}
                    />
                    <Tooltip
                      content={<WeeklyTrendsTooltip />}
                      cursor={{ fill: "rgba(241, 245, 249, 0.6)" }}
                    />
                    <Bar
                      dataKey="return_count"
                      isAnimationActive={false}
                      radius={[2, 2, 0, 0]}
                    >
                      {chartData.map((entry, index) => (
                        <Cell
                          key={`cell-${index}`}
                          fill={entry.is_current_week ? "#34d399" : "#059669"}
                        />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Bottom Section: Custodian Equipment Breakdown */}
      <section aria-labelledby="custodian-breakdown-heading" className="space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <h2 id="custodian-breakdown-heading" className="text-sm font-bold text-slate-900">
              Custodian Equipment Breakdown
            </h2>
            <p className="text-xs text-slate-500">
              Catalogue assets under direct librarian stewardship. Equipment can have multiple assigned custodians.
            </p>
          </div>
          {breakdowns && (
            <div className="inline-flex items-center gap-1.5 px-3 py-1 bg-slate-100 border border-slate-200 rounded text-xs text-slate-700">
              <Info className="h-3.5 w-3.5 text-slate-500 shrink-0" aria-hidden="true" />
              <span>
                Unassigned Equipment:{" "}
                <strong className="font-mono text-slate-900 tabular-nums">
                  {breakdowns.unassigned_items}
                </strong>{" "}
                items with zero custodians
              </span>
            </div>
          )}
        </div>

        {breakdownsError ? (
          <div className="p-4 bg-red-50 border border-red-200 rounded text-xs text-red-800 flex items-center justify-between">
            <span>{breakdownsError}</span>
            <Button variant="secondary" size="sm" onClick={() => fetchDashboardData(true)}>
              Retry
            </Button>
          </div>
        ) : loading && !breakdowns ? (
          <div className="h-40 bg-white border border-slate-200 rounded-md p-4 animate-pulse"></div>
        ) : (
          <div className="bg-white rounded-md border border-slate-200 overflow-hidden">
            <Table bordered={false}>
              <TableHeader>
                <TableRow>
                  <TableHead>Custodian</TableHead>
                  <TableHead className="w-32 text-right">Total Assigned</TableHead>
                  <TableHead className="w-28 text-right">Active</TableHead>
                  <TableHead className="w-28 text-right">Archived</TableHead>
                  <TableHead className="w-32 text-right">Currently Out</TableHead>
                  <TableHead className="w-24 text-right">Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {breakdowns?.custodian_breakdown?.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={6} className="text-center py-6 text-xs text-slate-500">
                      No eligible Librarian custodians found in system.
                    </TableCell>
                  </TableRow>
                ) : (
                  breakdowns?.custodian_breakdown?.map((custodian) => (
                    <TableRow key={custodian.custodian_id}>
                      <TableCell>
                        <Link
                          to={`/custodians/${custodian.custodian_id}`}
                          className="font-medium text-xs text-slate-900 hover:text-emerald-700 hover:underline"
                        >
                          {custodian.email}
                        </Link>
                      </TableCell>
                      <TableCell align="right">
                        <span className="font-mono font-bold text-xs text-slate-900 tabular-nums">
                          {custodian.total_items}
                        </span>
                      </TableCell>
                      <TableCell align="right">
                        <span className="font-mono text-xs text-slate-700 tabular-nums">
                          {custodian.active_items}
                        </span>
                      </TableCell>
                      <TableCell align="right">
                        <span className="font-mono text-xs text-slate-500 tabular-nums">
                          {custodian.archived_items}
                        </span>
                      </TableCell>
                      <TableCell align="right">
                        <span
                          className={`font-mono text-xs font-semibold tabular-nums ${
                            custodian.items_out > 0 ? "text-indigo-700" : "text-slate-500"
                          }`}
                        >
                          {custodian.items_out}
                        </span>
                      </TableCell>
                      <TableCell align="right">
                        <Link to={`/custodians/${custodian.custodian_id}`}>
                          <Button
                            variant="secondary"
                            size="sm"
                            icon={ExternalLink}
                            className="h-7 px-2 text-[11px]"
                            title="Inspect assigned equipment assets"
                          >
                            View
                          </Button>
                        </Link>
                      </TableCell>
                    </TableRow>
                  ))
                )}
              </TableBody>
            </Table>
          </div>
        )}
      </section>
    </div>
  );
}
