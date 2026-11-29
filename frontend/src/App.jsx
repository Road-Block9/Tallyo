import React from "react";
import { Routes, Route, Navigate } from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { NotificationProvider } from "./context/NotificationContext";
import { ProtectedRoute, PublicOnlyRoute } from "./components/auth/ProtectedRoute";
import { AuthenticatedLayout } from "./components/layout/AuthenticatedLayout";
import { Login } from "./pages/Login";
import { Register } from "./pages/Register";
import { NotFound } from "./pages/NotFound";
import { EquipmentList } from "./pages/EquipmentList";
import { EquipmentDetail } from "./pages/EquipmentDetail";
import { LoanList } from "./pages/LoanList";
import { LoanDetail } from "./pages/LoanDetail";
import { MyLoans } from "./pages/MyLoans";
import { CustodianList } from "./pages/CustodianList";
import { CustodianDetail } from "./pages/CustodianDetail";
import { OverdueAlerts } from "./pages/OverdueAlerts";
import { Dashboard } from "./pages/Dashboard";

function RootRedirect() {
  const { user, isLoading } = useAuth();

  if (isLoading) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center p-6">
        <div className="flex flex-col items-center gap-2.5">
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
          <span className="text-xs font-semibold text-slate-600">Initializing session...</span>
        </div>
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  return <Navigate to={user.role === "librarian" ? "/dashboard" : "/items"} replace />;
}

export default function App() {
  return (
    <AuthProvider>
      <NotificationProvider>
        <Routes>
        {/* Root Redirect based on role */}
        <Route path="/" element={<RootRedirect />} />

        {/* Public Authentication Routes (Stand-alone, outside authenticated layout) */}
        <Route
          path="/login"
          element={
            <PublicOnlyRoute>
              <Login />
            </PublicOnlyRoute>
          }
        />
        <Route
          path="/register"
          element={
            <PublicOnlyRoute>
              <Register />
            </PublicOnlyRoute>
          }
        />

        {/* Authenticated Parent Route with Persistent Application Shell */}
        <Route
          element={
            <ProtectedRoute>
              <AuthenticatedLayout />
            </ProtectedRoute>
          }
        >
          {/* Shared Catalogue Routes (Both Librarian and Member) */}
          <Route path="/items" element={<EquipmentList />} />
          <Route path="/items/:itemId" element={<EquipmentDetail />} />

          {/* Shared Loan Detail Route (Role-appropriate data returned by backend) */}
          <Route path="/loans/:loanId" element={<LoanDetail />} />

          {/* Librarian-Only Routes */}
          <Route
            path="/dashboard"
            element={
              <ProtectedRoute allowedRoles={["librarian"]}>
                <Dashboard />
              </ProtectedRoute>
            }
          />
          <Route
            path="/loans"
            element={
              <ProtectedRoute allowedRoles={["librarian"]}>
                <LoanList />
              </ProtectedRoute>
            }
          />
          <Route
            path="/custodians"
            element={
              <ProtectedRoute allowedRoles={["librarian"]}>
                <CustodianList />
              </ProtectedRoute>
            }
          />
          <Route
            path="/custodians/:custodianId"
            element={
              <ProtectedRoute allowedRoles={["librarian"]}>
                <CustodianDetail />
              </ProtectedRoute>
            }
          />
          <Route
            path="/alerts"
            element={
              <ProtectedRoute allowedRoles={["librarian"]}>
                <OverdueAlerts />
              </ProtectedRoute>
            }
          />

          {/* Member-Only Routes */}
          <Route
            path="/my-loans"
            element={
              <ProtectedRoute allowedRoles={["member"]}>
                <MyLoans />
              </ProtectedRoute>
            }
          />

          {/* 404 Not Found within Layout */}
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
      </NotificationProvider>
    </AuthProvider>
  );
}
