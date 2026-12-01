import React, { useState } from "react";
import { Link, useNavigate, useLocation } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { Button } from "../components/ui/Button";
import { Input } from "../components/ui/Input";
import { Eye, EyeOff, Lock, Mail, AlertCircle, CheckCircle2 } from "lucide-react";

export function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);

  const [fieldErrors, setFieldErrors] = useState({});
  const [serverError, setServerError] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  // Success message passed from registration
  const registeredMessage = location.state?.registeredMessage;

  const validate = () => {
    const errors = {};
    if (!email.trim()) {
      errors.email = "Email address is required.";
    } else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
      errors.email = "Please enter a valid email address.";
    }

    if (!password) {
      errors.password = "Password is required.";
    }

    setFieldErrors(errors);
    return Object.keys(errors).length === 0;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setServerError("");

    if (!validate() || isSubmitting) {
      return;
    }

    setIsSubmitting(true);
    try {
      const authenticatedUser = await login(email.trim(), password);
      // Determine redirection destination
      const destination =
        location.state?.from?.pathname ||
        (authenticatedUser.role === "librarian" ? "/dashboard" : "/items");
      navigate(destination, { replace: true });
    } catch (err) {
      setServerError(err.message || "Invalid email or password. Please try again.");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#F3F5FA] flex flex-col justify-center py-12 sm:px-6 lg:px-8 font-sans">
      <div className="sm:mx-auto sm:w-full sm:max-w-md">
        {/* Brand Header */}
        <div className="flex items-center justify-center gap-2.5 mb-2">
          <span
            className="h-10 w-10 rounded-full bg-[#2457F5] flex items-center justify-center text-white shadow-sm shrink-0"
            aria-hidden="true"
          >
            <svg
              className="h-5 w-5"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2.4"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M7 7h10" />
              <path d="M12 7v11" />
              <circle cx="12" cy="12" r="9" strokeOpacity="0.35" />
            </svg>
          </span>
          <span className="text-2xl font-bold tracking-tight text-[#111827]">Tallyo</span>
        </div>
        <h1 className="mt-4 text-center text-2xl font-bold tracking-tight text-[#111827]">
          Sign in to your account
        </h1>
      </div>

      <div className="mt-6 sm:mx-auto sm:w-full sm:max-w-md px-3 sm:px-0">
        <div className="bg-white py-7 sm:py-8 px-5 sm:px-8 border border-[#ECEEF4] rounded-[24px] shadow-[0_2px_12px_rgba(17,24,39,0.04)]">
          {/* Registration Success Banner */}
          {registeredMessage && (
            <div
              className="mb-5 p-3 rounded-xl bg-[#ECFCCB] border border-[#D9F99D] text-xs text-[#3F6212] flex items-center gap-2"
              role="status"
            >
              <CheckCircle2 className="h-4 w-4 shrink-0 text-[#65A30D]" aria-hidden="true" />
              <span>{registeredMessage}</span>
            </div>
          )}

          {/* Server Error Alert */}
          {serverError && (
            <div
              className="mb-5 p-3 rounded-xl bg-[#FFF1F2] border border-[#FECDD3] text-xs text-[#BE123C] flex items-start gap-2"
              role="alert"
            >
              <AlertCircle className="h-4 w-4 shrink-0 text-[#F43F5E] mt-0.5" aria-hidden="true" />
              <span>{serverError}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4" noValidate>
            <Input
              id="login-email"
              label="Email address"
              type="email"
              autoComplete="email"
              icon={Mail}
              placeholder="name@organization.org"
              value={email}
              onChange={(e) => {
                setEmail(e.target.value);
                if (fieldErrors.email) setFieldErrors((prev) => ({ ...prev, email: "" }));
                if (serverError) setServerError("");
              }}
              error={fieldErrors.email}
              required
              disabled={isSubmitting}
            />

            <Input
              id="login-password"
              label="Password"
              type={showPassword ? "text" : "password"}
              autoComplete="current-password"
              icon={Lock}
              placeholder="••••••••"
              value={password}
              onChange={(e) => {
                setPassword(e.target.value);
                if (fieldErrors.password) setFieldErrors((prev) => ({ ...prev, password: "" }));
                if (serverError) setServerError("");
              }}
              error={fieldErrors.password}
              required
              disabled={isSubmitting}
              endSlot={
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  className="text-slate-400 hover:text-slate-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-900 rounded p-0.5"
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  tabIndex={-1}
                >
                  {showPassword ? (
                    <EyeOff className="h-4 w-4" aria-hidden="true" />
                  ) : (
                    <Eye className="h-4 w-4" aria-hidden="true" />
                  )}
                </button>
              }
            />

            <div className="pt-2">
              <Button
                type="submit"
                variant="primary"
                className="w-full"
                isLoading={isSubmitting}
                disabled={isSubmitting}
              >
                Sign In
              </Button>
            </div>
          </form>

          {/* Link to Registration */}
          <div className="mt-6 pt-5 border-t border-slate-200 text-center">
            <p className="text-xs text-slate-500">
              Need an equipment borrowing account?{" "}
              <Link
                to="/register"
                className="font-semibold text-[#2457F5] hover:text-emerald-800 underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-700 rounded px-1"
              >
                Register as Member
              </Link>
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
