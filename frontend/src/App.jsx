import React, { useState, useEffect, useCallback } from "react";
import { apiClient } from "./api/client";

export default function App() {
  const [healthStatus, setHealthStatus] = useState({
    loading: true,
    data: null,
    error: null,
    checkedAt: null,
  });

  const checkHealth = useCallback(async () => {
    setHealthStatus((prev) => ({ ...prev, loading: true, error: null }));
    try {
      const data = await apiClient.getHealth();
      setHealthStatus({
        loading: false,
        data,
        error: null,
        checkedAt: new Date().toLocaleTimeString(),
      });
    } catch (err) {
      setHealthStatus({
        loading: false,
        data: null,
        error: err.message || "Failed to reach backend",
        checkedAt: new Date().toLocaleTimeString(),
      });
    }
  }, []);

  useEffect(() => {
    checkHealth();
  }, [checkHealth]);

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col justify-between p-6">
      <header className="max-w-4xl w-full mx-auto pt-8">
        <div className="flex items-center justify-between border-b border-slate-200 pb-4">
          <div className="flex items-center space-x-3">
            <span className="text-2xl font-bold tracking-tight text-slate-900">Tallyo</span>
            <span className="bg-indigo-100 text-indigo-700 text-xs px-2.5 py-0.5 rounded-full font-medium">
              Module 1 Foundation
            </span>
          </div>
          <span className="text-sm text-slate-500">Shared Equipment Lending System</span>
        </div>
      </header>

      <main className="max-w-4xl w-full mx-auto my-12 space-y-6">
        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-8">
          <h1 className="text-2xl font-semibold text-slate-900 mb-2">
            System Initialization & Verification
          </h1>
          <p className="text-slate-600 mb-6">
            Tallyo replaces manual equipment sign-out sheets with a centralized web management
            system. This initial screen verifies frontend configuration, Tailwind CSS integration,
            and real-time communication with the Flask backend API.
          </p>

          <div className="border border-slate-200 rounded-lg p-5 bg-slate-50 space-y-4">
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium text-slate-700">Backend API Connectivity</span>
              <button
                onClick={checkHealth}
                disabled={healthStatus.loading}
                className="inline-flex items-center px-3 py-1.5 text-xs font-medium rounded-md bg-white border border-slate-300 text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-indigo-500 disabled:opacity-50 transition"
              >
                {healthStatus.loading ? "Checking..." : "Re-check Health"}
              </button>
            </div>

            <div className="flex items-center space-x-3">
              <span
                className={`h-3 w-3 rounded-full ${
                  healthStatus.loading
                    ? "bg-amber-400 animate-pulse"
                    : healthStatus.data?.status === "ok"
                    ? "bg-emerald-500"
                    : "bg-rose-500"
                }`}
              />
              <span className="text-sm font-semibold text-slate-800">
                {healthStatus.loading
                  ? "Connecting to /api/health..."
                  : healthStatus.data?.status === "ok"
                  ? "Connected to Flask Backend"
                  : "Backend Unavailable"}
              </span>
            </div>

            {healthStatus.data && (
              <div className="bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs rounded-md p-3 font-mono">
                <div>status: {healthStatus.data.status}</div>
                <div>service: {healthStatus.data.service}</div>
                <div className="text-emerald-600 mt-1">
                  Checked at: {healthStatus.checkedAt} via Vite Proxy (<code>/api/health</code>)
                </div>
              </div>
            )}

            {healthStatus.error && (
              <div className="bg-rose-50 border border-rose-200 text-rose-800 text-xs rounded-md p-3">
                <div className="font-semibold mb-1">Connection Error</div>
                <div>{healthStatus.error}</div>
                <div className="text-rose-600 mt-1">Last attempted: {healthStatus.checkedAt}</div>
              </div>
            )}
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="bg-white p-5 rounded-lg border border-slate-200 shadow-sm text-sm">
            <h3 className="font-medium text-slate-900 mb-2">Architecture Configuration</h3>
            <ul className="text-slate-600 space-y-1 list-disc list-inside">
              <li>React 18 with Vite development build</li>
              <li>Tailwind CSS utility styling</li>
              <li>Vite development proxy: <code>/api → http://127.0.0.1:5000</code></li>
              <li>Native Fetch API client with credentials inclusion</li>
            </ul>
          </div>
          <div className="bg-white p-5 rounded-lg border border-slate-200 shadow-sm text-sm">
            <h3 className="font-medium text-slate-900 mb-2">Upcoming Modules</h3>
            <ul className="text-slate-600 space-y-1 list-disc list-inside">
              <li>Module 2: PostgreSQL models & migrations</li>
              <li>Module 3: Authentication & server-side roles</li>
              <li>Module 4–6: Catalogue, lending rules & audit trails</li>
            </ul>
          </div>
        </div>
      </main>

      <footer className="max-w-4xl w-full mx-auto text-center text-xs text-slate-400 py-4 border-t border-slate-200">
        Tallyo Shared Equipment Lending Management System &bull; Batch 1.3
      </footer>
    </div>
  );
}
