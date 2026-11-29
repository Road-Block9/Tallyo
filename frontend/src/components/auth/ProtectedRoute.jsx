import React from "react";
import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";

/**
 * Loading screen displayed while verifying active session cookie.
 * Prevents protected content from flashing before session authenticity is verified.
 */
function SessionVerifyingState() {
  return (
    <div className="min-h-screen bg-slate-50 flex items-center justify-center p-6" role="status">
      <div className="flex flex-col items-center gap-3">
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
          Verifying session...
        </span>
      </div>
    </div>
  );
}

/**
 * Route protection wrapper.
 * Requires an active authenticated session.
 * Enforces role-based access control (RBAC).
 */
export function ProtectedRoute({ children, allowedRoles }) {
  const { user, isLoading } = useAuth();
  const location = useLocation();

  if (isLoading) {
    return <SessionVerifyingState />;
  }

  if (!user) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  if (allowedRoles && allowedRoles.length > 0 && !allowedRoles.includes(user.role)) {
    // Redirect to legitimate landing page based on role
    const defaultDestination = user.role === "librarian" ? "/dashboard" : "/items";
    return <Navigate to={defaultDestination} replace />;
  }

  return children;
}

/**
 * Public-only route wrapper for Login and Registration.
 * Redirects already-authenticated users to their respective operational dashboard.
 */
export function PublicOnlyRoute({ children }) {
  const { user, isLoading } = useAuth();
  const location = useLocation();

  if (isLoading) {
    return <SessionVerifyingState />;
  }

  if (user) {
    // If the user had a previous target page stored in state, respect it if valid
    const fromPath = location.state?.from?.pathname;
    if (fromPath && fromPath !== "/login" && fromPath !== "/register") {
      return <Navigate to={fromPath} replace />;
    }
    const defaultDestination = user.role === "librarian" ? "/dashboard" : "/items";
    return <Navigate to={defaultDestination} replace />;
  }

  return children;
}
