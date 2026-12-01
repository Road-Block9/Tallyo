import React from "react";
import { Link } from "react-router-dom";
import { Button } from "../components/ui/Button";
import { ArrowLeft, FileQuestion } from "lucide-react";
import { useAuth } from "../context/AuthContext";

export function NotFound() {
  const { user } = useAuth();
  const returnDestination = user ? (user.role === "librarian" ? "/dashboard" : "/items") : "/login";

  return (
    <div className="min-h-[60vh] flex flex-col items-center justify-center p-6 text-center font-sans">
      <div className="h-14 w-14 rounded-2xl bg-white border border-[#ECEEF4] shadow-[0_2px_10px_rgba(17,24,39,0.03)] flex items-center justify-center text-[#2457F5] mb-4">
        <FileQuestion className="h-6 w-6" aria-hidden="true" />
      </div>

      <span className="text-xs font-mono font-semibold uppercase tracking-wider text-[#9CA3AF]">
        404 Not Found
      </span>

      <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-[#111827] mt-1 mb-2">
        Page does not exist
      </h1>

      <p className="text-sm text-[#6B7280] max-w-md mb-6 leading-relaxed">
        The requested URL was not recognized. Please check the address or return to the main operational workspace.
      </p>

      <Link to={returnDestination}>
        <Button variant="primary" icon={ArrowLeft}>
          Return to {user ? (user.role === "librarian" ? "Dashboard" : "Catalogue") : "Sign In"}
        </Button>
      </Link>
    </div>
  );
}
