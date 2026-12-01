import React, { useState, useEffect, useCallback, useRef } from "react";
import { Link, useNavigate } from "react-router-dom";
import { apiClient } from "../api/client";
import { Card, CardHeader, CardTitle, CardContent } from "../components/ui/Card";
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
  Package,
  ArrowLeftRight,
  RotateCcw,
  AlertTriangle,
  ChevronRight,
  Check,
  Clock,
  Info,
  ExternalLink,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";

/**
 * Custom Dark Tooltip matching the reference Progress card tooltip.
 */
function WeeklyTrendsTooltip({ active, payload }) {
  if (active && payload && payload.length) {
    const data = payload[0].payload;
    return (
      <div className="bg-[#1A1D23] text-white rounded-xl px-3 py-2 text-xs shadow-lg">
        <p className="font-semibold text-white/90">{data.rangeLabel}</p>
        <div className="mt-1 flex items-center justify-between gap-3">
          <span className="text-gray-300">Returns:</span>
          <span className="font-mono font-bold text-[#C8F169] tabular-nums">
            {data.return_count}
          </span>
        </div>
      </div>
    );
  }
  return null;
}

const AVATAR_PALETTES = [
  "bg-[#DBEAFE] text-[#1D4ED8]",
  "bg-[#FEF3C7] text-[#B45309]",
  "bg-[#FCE7F3] text-[#BE185D]",
  "bg-[#ECFCCB] text-[#3F6212]",
];

/**
 * Operational Dashboard Page (/dashboard) — Colorful UI Redesign.
 * Matches the reference layout:
 * - Left 8 cols: Lime-green gradient welcome + 4 floating KPI cards + Royal Blue CTA;
 *   Custodian Equipment Breakdown; Warm-orange Status Capsule Distribution.
 * - Right 4 cols: Periwinkle/Royal-Blue Return Trends bar chart; Matte-black Circulation Status card.
 */
export function Dashboard() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [kpis, setKpis] = useState(null);
  const [breakdowns, setBreakdowns] = useState(null);
  const [returnTrends, setReturnTrends] = useState(null);
  const [kpisError, setKpisError] = useState(null);
  const [breakdownsError, setBreakdownsError] = useState(null);
  const [trendsError, setTrendsError] = useState(null);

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

    const [kpiRes, breakdownRes, trendsRes] = await Promise.allSettled([
      apiClient.getDashboardKpis(),
      apiClient.getDashboardBreakdowns(),
      apiClient.getDashboardReturnTrends(),
    ]);

    if (!isMountedRef.current) return;

    if (kpiRes.status === "fulfilled") {
      setKpis(kpiRes.value);
      setKpisError(null);
    } else {
      setKpisError(kpiRes.reason?.message || "Failed to load operational KPIs.");
    }

    if (breakdownRes.status === "fulfilled") {
      setBreakdowns(breakdownRes.value);
      setBreakdownsError(null);
    } else {
      setBreakdownsError(breakdownRes.reason?.message || "Failed to load breakdown analytics.");
    }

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

  const chartData = React.useMemo(() => {
    if (!returnTrends || !returnTrends.weekly_returns) return [];
    return returnTrends.weekly_returns.map((w, index) => {
      const isCurrentWeek = index === returnTrends.weekly_returns.length - 1;
      const startDate = new Date(w.week_start + "T00:00:00Z");
      const shortMonth = startDate.toLocaleDateString("en-US", {
        month: "short",
        day: "numeric",
        timeZone: "UTC",
      });
      return {
        ...w,
        displayCount: w.return_count > 0 ? w.return_count : 0.3,
        label: isCurrentWeek ? `${shortMonth}*` : shortMonth,
        rangeLabel: `${w.week_start} to ${w.week_end}`,
        is_current_week: isCurrentWeek,
      };
    });
  }, [returnTrends]);

  const total8WeekReturns = React.useMemo(() => {
    return chartData.reduce((acc, item) => acc + (item.return_count || 0), 0);
  }, [chartData]);

  const statusStats = React.useMemo(() => {
    if (!breakdowns || !breakdowns.loan_status_breakdown) {
      return { total: 0, items: [], completionPct: 0 };
    }
    const items = breakdowns.loan_status_breakdown;
    const total = items.reduce((acc, curr) => acc + (curr.count || 0), 0);
    const returnedCount = items.find((i) => i.status === "returned")?.count || 0;
    const completionPct = total > 0 ? Math.round((returnedCount / total) * 100) : 0;
    return { total, items, completionPct };
  }, [breakdowns]);

  const displayName = user?.email ? user.email.split("@")[0] : "Librarian";

  const statusDarkMeta = {
    returned: {
      label: "Returned",
      icon: Check,
      badgeClass: "bg-[#C8F169] text-[#111827]",
      barColor: "bg-[#65A30D]",
    },
    issued: {
      label: "Issued",
      icon: ArrowLeftRight,
      badgeClass: "bg-[#2457F5] text-white",
      barColor: "bg-[#2457F5]",
    },
    requested: {
      label: "Requested",
      icon: Clock,
      badgeClass: "bg-[#F59E0B] text-white",
      barColor: "bg-[#F59E0B]",
    },
    lost: {
      label: "Lost",
      icon: AlertTriangle,
      badgeClass: "bg-white/20 text-white",
      barColor: "bg-[#94A3B8]",
    },
  };

  return (
    <div className="space-y-6 font-sans">
      {/* Main Bento Grid: 8 cols left + 4 cols right */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        {/* LEFT COLUMN (8 cols) */}
        <div className="lg:col-span-8 space-y-5">
          {/* Top Lime-Green Gradient Hero Banner with 4 Floating White KPI Cards */}
          <section
            aria-labelledby="kpi-heading"
            className="rounded-[24px] p-5 sm:p-6 bg-[linear-gradient(125deg,#C8F169_0%,#DCF898_55%,#F1F9DF_100%)] shadow-[0_2px_12px_rgba(17,24,39,0.03)]"
          >
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-4">
              <div>
                <h1
                  id="kpi-heading"
                  className="text-2xl sm:text-3xl font-bold tracking-tight text-[#111827] capitalize"
                >
                  Welcome in, {displayName}
                </h1>
                <p className="text-xs text-[#374151] mt-1">
                  Tallyo equipment lending statistics &amp; live inventory overview.
                </p>
              </div>
              <Button
                variant="secondary"
                size="sm"
                icon={RefreshCw}
                isLoading={refreshing}
                onClick={() => fetchDashboardData(true)}
                className="self-start sm:self-auto"
                title="Refresh dashboard metrics"
              >
                Refresh
              </Button>
            </div>

            {kpisError ? (
              <div className="p-4 rounded-2xl bg-white/90 border border-[#FECDD3] text-xs text-[#BE123C] flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <AlertCircle className="h-4 w-4 text-[#F43F5E] shrink-0" aria-hidden="true" />
                  <span>Failed to load operational KPIs: {kpisError}</span>
                </div>
                <Button variant="secondary" size="sm" onClick={() => fetchDashboardData(true)}>
                  Retry
                </Button>
              </div>
            ) : loading && !kpis ? (
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
                {[1, 2, 3, 4, 5].map((i) => (
                  <div
                    key={i}
                    className="bg-white/80 rounded-2xl p-4 h-32 animate-pulse"
                  />
                ))}
              </div>
            ) : (
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
                {/* KPI 1: Total Items */}
                <button
                  type="button"
                  onClick={() => navigate("/items")}
                  className="bg-white rounded-2xl p-4 shadow-[0_4px_12px_rgba(17,24,39,0.04)] flex flex-col items-center text-center hover:-translate-y-0.5 transition-transform cursor-pointer"
                >
                  <span className="h-9 w-9 rounded-full bg-[#F59E0B] text-white flex items-center justify-center mb-2.5 shadow-xs">
                    <Package className="h-4 w-4" aria-hidden="true" />
                  </span>
                  <span className="text-xs font-semibold text-[#111827]">Total Items</span>
                  <span className="text-[11px] text-[#6B7280] mt-0.5">Catalogue</span>
                  <span className="text-2xl font-bold text-[#111827] tabular-nums mt-2">
                    {kpis?.total_items ?? 0}
                  </span>
                </button>

                {/* KPI 2: Items Out */}
                <button
                  type="button"
                  onClick={() => navigate("/loans?status=issued")}
                  className="bg-white rounded-2xl p-4 shadow-[0_4px_12px_rgba(17,24,39,0.04)] flex flex-col items-center text-center hover:-translate-y-0.5 transition-transform cursor-pointer"
                >
                  <span className="h-9 w-9 rounded-full bg-[#2457F5] text-white flex items-center justify-center mb-2.5 shadow-xs">
                    <ArrowLeftRight className="h-4 w-4" aria-hidden="true" />
                  </span>
                  <span className="text-xs font-semibold text-[#111827]">Items Out</span>
                  <span className="text-[11px] text-[#6B7280] mt-0.5">On loan</span>
                  <span className="text-2xl font-bold text-[#111827] tabular-nums mt-2">
                    {kpis?.items_out ?? 0}
                  </span>
                </button>

                {/* KPI 3: Returns This Week */}
                <button
                  type="button"
                  onClick={() => navigate("/loans?status=returned")}
                  className="bg-white rounded-2xl p-4 shadow-[0_4px_12px_rgba(17,24,39,0.04)] flex flex-col items-center text-center hover:-translate-y-0.5 transition-transform cursor-pointer"
                >
                  <span className="h-9 w-9 rounded-full bg-[#0EA5E9] text-white flex items-center justify-center mb-2.5 shadow-xs">
                    <RotateCcw className="h-4 w-4" aria-hidden="true" />
                  </span>
                  <span className="text-xs font-semibold text-[#111827]">Returns</span>
                  <span className="text-[11px] text-[#6B7280] mt-0.5">This week</span>
                  <span className="text-2xl font-bold text-[#111827] tabular-nums mt-2">
                    {kpis?.returns_this_week ?? 0}
                  </span>
                </button>

                {/* KPI 4: Overdue Items */}
                <button
                  type="button"
                  onClick={() => navigate("/alerts")}
                  className="bg-white rounded-2xl p-4 shadow-[0_4px_12px_rgba(17,24,39,0.04)] flex flex-col items-center text-center hover:-translate-y-0.5 transition-transform cursor-pointer"
                >
                  <span
                    className={`h-9 w-9 rounded-full text-white flex items-center justify-center mb-2.5 shadow-xs ${
                      (kpis?.overdue_items ?? 0) > 0 ? "bg-[#F43F5E]" : "bg-[#2457F5]"
                    }`}
                  >
                    <AlertTriangle className="h-4 w-4" aria-hidden="true" />
                  </span>
                  <span className="text-xs font-semibold text-[#111827]">Overdue</span>
                  <span className="text-[11px] text-[#6B7280] mt-0.5">
                    {(kpis?.overdue_items ?? 0) > 0 ? "Action required" : "All clear"}
                  </span>
                  <span
                    className={`text-2xl font-bold tabular-nums mt-2 ${
                      (kpis?.overdue_items ?? 0) > 0 ? "text-[#F43F5E]" : "text-[#111827]"
                    }`}
                  >
                    {kpis?.overdue_items ?? 0}
                  </span>
                </button>

                {/* Action Card: Royal Blue Full Stats / Loans CTA */}
                <button
                  type="button"
                  onClick={() => navigate("/loans")}
                  className="col-span-2 sm:col-span-1 bg-[#2457F5] hover:bg-[#1D4ED8] text-white rounded-2xl p-4 flex sm:flex-col items-center sm:items-start justify-between shadow-sm transition-colors cursor-pointer text-left"
                >
                  <div>
                    <span className="text-sm font-bold leading-snug block">
                      Manage
                    </span>
                    <span className="text-sm font-bold leading-snug block">
                      Loans
                    </span>
                  </div>
                  <span className="h-8 w-8 rounded-full bg-white text-[#2457F5] flex items-center justify-center shrink-0">
                    <ChevronRight className="h-4 w-4" aria-hidden="true" />
                  </span>
                </button>
              </div>
            )}
          </section>

          {/* Custodian Equipment Breakdown Card */}
          <Card>
            <CardHeader className="mb-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <CardTitle className="text-lg">Custodian Equipment Breakdown</CardTitle>
                <div className="flex items-center gap-2 flex-wrap">
                  {breakdowns && (
                    <span className="inline-flex items-center gap-1.5 px-3 py-1 bg-[#F3F5FA] border border-[#ECEEF4] rounded-full text-xs text-[#5A6072]">
                      <Info className="h-3.5 w-3.5 text-[#2457F5] shrink-0" aria-hidden="true" />
                      <span>
                        Unassigned:{" "}
                        <strong className="font-mono text-[#111827] tabular-nums">
                          {breakdowns.unassigned_items}
                        </strong>
                      </span>
                    </span>
                  )}
                  <Link to="/custodians">
                    <Button variant="secondary" size="sm">
                      All Custodians
                    </Button>
                  </Link>
                </div>
              </div>
            </CardHeader>
            <CardContent>
              {breakdownsError ? (
                <div className="p-4 bg-[#FFF1F2] border border-[#FECDD3] rounded-2xl text-xs text-[#BE123C] flex items-center justify-between">
                  <span>{breakdownsError}</span>
                  <Button variant="secondary" size="sm" onClick={() => fetchDashboardData(true)}>
                    Retry
                  </Button>
                </div>
              ) : loading && !breakdowns ? (
                <div className="space-y-3 animate-pulse">
                  {[1, 2, 3].map((i) => (
                    <div key={i} className="h-12 bg-[#F3F5FA] rounded-2xl" />
                  ))}
                </div>
              ) : breakdowns?.custodian_breakdown?.length === 0 ? (
                <div className="py-8 text-center text-xs text-[#6B7280]">
                  No eligible Librarian custodians found in system.
                </div>
              ) : (
                <div className="space-y-2.5">
                  {breakdowns?.custodian_breakdown?.map((custodian, idx) => {
                    const initial = (custodian.email || "C").charAt(0).toUpperCase();
                    const avatarColor = AVATAR_PALETTES[idx % AVATAR_PALETTES.length];
                    return (
                      <div
                        key={custodian.custodian_id}
                        className="p-3 rounded-2xl bg-[#F8F9FC] border border-[#ECEEF4] flex flex-col sm:flex-row sm:items-center justify-between gap-3 hover:bg-[#F3F5FC] transition-colors"
                      >
                        <div className="flex items-center gap-3 min-w-0">
                          <span
                            className={`h-9 w-9 rounded-full font-bold text-xs flex items-center justify-center shrink-0 ${avatarColor}`}
                            aria-hidden="true"
                          >
                            {initial}
                          </span>
                          <div className="min-w-0">
                            <Link
                              to={`/custodians/${custodian.custodian_id}`}
                              className="text-sm font-semibold text-[#111827] hover:text-[#2457F5] hover:underline truncate block"
                            >
                              {custodian.email}
                            </Link>
                            <span className="text-xs text-[#6B7280]">
                              {custodian.active_items} active · {custodian.archived_items} archived
                            </span>
                          </div>
                        </div>

                        <div className="flex items-center gap-2 flex-wrap sm:shrink-0">
                          <span className="px-3 py-1 rounded-full bg-[#DBEAFE] text-[#1D4ED8] text-xs font-semibold tabular-nums">
                            {custodian.total_items} Assigned
                          </span>
                          <span
                            className={`px-3 py-1 rounded-full text-xs font-semibold tabular-nums ${
                              custodian.items_out > 0
                                ? "bg-[#FEF3C7] text-[#B45309]"
                                : "bg-[#ECFCCB] text-[#3F6212]"
                            }`}
                          >
                            {custodian.items_out} Out
                          </span>
                          <Link to={`/custodians/${custodian.custodian_id}`}>
                            <Button variant="secondary" size="sm" icon={ExternalLink}>
                              View
                            </Button>
                          </Link>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </CardContent>
          </Card>
        </div>

        {/* RIGHT COLUMN (4 cols) */}
        <div className="lg:col-span-4 space-y-5">
          {/* Top-Right Card: Weekly Return Trends (Periwinkle + Royal Blue Capsules) */}
          <Card>
            <CardHeader className="mb-2">
              <div className="flex items-center justify-between gap-2">
                <CardTitle className="text-lg">Return Trends</CardTitle>
                <span className="px-3 py-1 rounded-full border border-[#E2E6F0] text-xs font-medium text-[#5A6072]">
                  Last 8 weeks
                </span>
              </div>
              <div className="flex items-baseline gap-2.5 pt-2">
                <span className="text-3xl font-bold text-[#111827] tabular-nums">
                  {total8WeekReturns}
                </span>
                <span className="text-xs text-[#6B7280] leading-tight">
                  Returns checked in
                </span>
              </div>
            </CardHeader>
            <CardContent>
              {trendsError ? (
                <div className="p-3 bg-[#FFF1F2] border border-[#FECDD3] rounded-xl text-xs text-[#BE123C] flex items-center justify-between">
                  <span>{trendsError}</span>
                  <Button variant="secondary" size="sm" onClick={() => fetchDashboardData(true)}>
                    Retry
                  </Button>
                </div>
              ) : loading && !returnTrends ? (
                <div className="h-44 bg-[#F3F5FA] rounded-2xl animate-pulse" />
              ) : chartData.length === 0 ? (
                <div className="py-10 text-center text-xs text-[#6B7280]">
                  No weekly return data available.
                </div>
              ) : (
                <div className="h-48 w-full pt-2">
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
                      margin={{ top: 8, right: 4, left: -26, bottom: 0 }}
                      barCategoryGap="24%"
                    >
                      <XAxis
                        dataKey="label"
                        tick={{ fontSize: 10, fill: "#6B7280", fontWeight: 500 }}
                        axisLine={false}
                        tickLine={false}
                      />
                      <YAxis
                        allowDecimals={false}
                        tick={{ fontSize: 10, fill: "#9CA3AF" }}
                        axisLine={false}
                        tickLine={false}
                      />
                      <Tooltip
                        content={<WeeklyTrendsTooltip />}
                        cursor={{ fill: "rgba(36, 87, 245, 0.06)", radius: 12 }}
                      />
                      <Bar
                        dataKey="displayCount"
                        isAnimationActive={false}
                        radius={[999, 999, 999, 999]}
                      >
                        {chartData.map((entry, index) => (
                          <Cell
                            key={`cell-${index}`}
                            fill={
                              entry.is_current_week && entry.return_count > 0
                                ? "#2457F5"
                                : entry.return_count > 0
                                ? "#7FA2FA"
                                : "#DCE4FA"
                            }
                          />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </CardContent>
          </Card>

          {/* Bottom-Right Dark Card: Circulation Status (matching Onboarding Task card) */}
          <div className="bg-[#16181D] text-white rounded-[24px] p-5 sm:p-6 shadow-md">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-base font-bold tracking-tight">Circulation Status</h2>
              <span className="text-lg font-semibold text-[#C8F169] tabular-nums">
                {statusStats.completionPct}%
              </span>
            </div>

            {breakdownsError ? (
              <p className="text-xs text-rose-300">{breakdownsError}</p>
            ) : loading && !breakdowns ? (
              <div className="space-y-3 animate-pulse">
                {[1, 2, 3, 4].map((i) => (
                  <div key={i} className="h-11 bg-white/10 rounded-2xl" />
                ))}
              </div>
            ) : statusStats.total === 0 ? (
              <p className="text-xs text-gray-400 py-4">
                No loan records have been created yet.
              </p>
            ) : (
              <div className="space-y-3">
                {statusStats.items.map((st) => {
                  const meta = statusDarkMeta[st.status] || {
                    label: st.status,
                    icon: Package,
                    badgeClass: "bg-white/15 text-white",
                  };
                  const Icon = meta.icon;
                  const pct =
                    statusStats.total > 0
                      ? Math.round((st.count / statusStats.total) * 100)
                      : 0;
                  return (
                    <div
                      key={st.status}
                      className="flex items-center justify-between gap-3 py-1.5"
                    >
                      <div className="flex items-center gap-3 min-w-0">
                        <span className="h-9 w-9 rounded-full bg-white/10 text-white flex items-center justify-center shrink-0">
                          <Icon className="h-4 w-4" aria-hidden="true" />
                        </span>
                        <div className="min-w-0">
                          <div className="text-sm font-medium text-white truncate">
                            {meta.label}
                          </div>
                          <div className="text-xs text-gray-400 tabular-nums">
                            {st.count} {st.count === 1 ? "loan" : "loans"} · {pct}%
                          </div>
                        </div>
                      </div>
                      <span
                        className={`h-6 w-6 rounded-full flex items-center justify-center text-[11px] font-bold shrink-0 ${meta.badgeClass}`}
                        aria-hidden="true"
                      >
                        {st.count}
                      </span>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
