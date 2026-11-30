/**
 * Lightweight native Fetch API client for Tallyo.
 * Uses relative API paths to communicate seamlessly in both development
 * (via Vite proxy) and production (Flask static serving).
 * Automatically includes credentials for session-based authentication.
 * Automatically manages CSRF token lifecycle for mutating requests (POST, PUT, DELETE).
 */

export class ApiError extends Error {
  constructor(message, status, data = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.data = data;
  }
}

let cachedCsrfToken = null;
let csrfPromise = null;
let unauthorizedHandler = null;

/**
 * Register callback invoked when an API request receives a 401 Unauthorized
 * on protected endpoints, allowing AuthContext to cleanly reset session state.
 */
export function setUnauthorizedHandler(handler) {
  unauthorizedHandler = handler;
}

/**
 * Retrieve the active CSRF token from backend if not already cached.
 */
async function fetchCsrfToken() {
  if (cachedCsrfToken) {
    return cachedCsrfToken;
  }
  if (csrfPromise) {
    return csrfPromise;
  }

  csrfPromise = (async () => {
    try {
      const response = await fetch("/api/auth/csrf", {
        method: "GET",
        credentials: "include",
      });
      if (!response.ok) {
        throw new Error(`Failed to fetch CSRF token: ${response.status}`);
      }
      const data = await response.json();
      cachedCsrfToken = data.csrf_token || null;
      return cachedCsrfToken;
    } catch (err) {
      cachedCsrfToken = null;
      throw err;
    } finally {
      csrfPromise = null;
    }
  })();

  return csrfPromise;
}

async function request(endpoint, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const defaultHeaders = {};

  // Attach Content-Type for JSON payloads unless sending FormData
  if (!(options.body instanceof FormData) && method !== "GET" && method !== "HEAD") {
    defaultHeaders["Content-Type"] = "application/json";
  }

  // Mutating requests require CSRF protection
  if (method !== "GET" && method !== "HEAD") {
    let token = (options.headers && options.headers["X-CSRFToken"]) || cachedCsrfToken;
    if (!token && endpoint !== "/api/auth/csrf") {
      try {
        token = await fetchCsrfToken();
      } catch {
        // Fallback: proceed without token, backend will reject with 400 CSRF Missing
      }
    }
    if (token) {
      defaultHeaders["X-CSRFToken"] = token;
    }
  }

  const config = {
    ...options,
    method,
    credentials: "include", // Essential for Flask-Login session cookies
    headers: {
      ...defaultHeaders,
      ...(options.headers || {}),
    },
  };

  let response;
  try {
    response = await fetch(endpoint, config);
  } catch (networkError) {
    throw new ApiError(
      "Unable to connect to the backend server. Please verify network connectivity or check if the backend service is running.",
      0,
      { originalError: networkError.message }
    );
  }

  // Parse JSON response if present
  let data = null;
  const contentType = response.headers.get("content-type");
  if (contentType && contentType.includes("application/json")) {
    try {
      data = await response.json();
    } catch {
      data = null;
    }
  }

  // Update cached CSRF token if backend provided a fresh one in JSON response (e.g. login, logout)
  if (data && data.csrf_token) {
    cachedCsrfToken = data.csrf_token;
  }

  if (!response.ok) {
    // If CSRF error occurred, invalidate cached token
    if (response.status === 400 && data && typeof data.message === "string" && data.message.toLowerCase().includes("csrf")) {
      cachedCsrfToken = null;
    }

    // Trigger unauthorized callback when session expires on protected endpoints
    if (response.status === 401 && endpoint !== "/api/auth/me" && endpoint !== "/api/auth/login") {
      if (typeof unauthorizedHandler === "function") {
        unauthorizedHandler();
      }
    }

    let errorMessage = (data && data.message) || (data && data.error);
    if (!errorMessage) {
      if (response.status === 403) {
        errorMessage = "You do not have permission to perform this action.";
      } else if (response.status === 404) {
        errorMessage = "The requested resource was not found.";
      } else if (response.status >= 500) {
        errorMessage = "An unexpected server error occurred. Please try again later.";
      } else {
        errorMessage = `HTTP error ${response.status}: ${response.statusText}`;
      }
    }
    throw new ApiError(errorMessage, response.status, data);
  }

  return data;
}

export const apiClient = {
  get: (endpoint, options = {}) => request(endpoint, { ...options, method: "GET" }),
  post: (endpoint, body, options = {}) =>
    request(endpoint, {
      ...options,
      method: "POST",
      body: body instanceof FormData ? body : JSON.stringify(body),
    }),
  put: (endpoint, body, options = {}) =>
    request(endpoint, {
      ...options,
      method: "PUT",
      body: JSON.stringify(body),
    }),
  patch: (endpoint, body, options = {}) =>
    request(endpoint, {
      ...options,
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  delete: (endpoint, options = {}) => request(endpoint, { ...options, method: "DELETE" }),

  // Health check
  getHealth: () => request("/api/health", { method: "GET" }),

  // Authentication helpers
  getCsrfToken: () => fetchCsrfToken(),
  setCsrfToken: (token) => {
    cachedCsrfToken = token;
  },
  clearCsrfToken: () => {
    cachedCsrfToken = null;
  },
  login: (credentials) =>
    request("/api/auth/login", {
      method: "POST",
      body: JSON.stringify(credentials),
    }),
  register: (userData) =>
    request("/api/auth/register", {
      method: "POST",
      body: JSON.stringify(userData),
    }),
  logout: () =>
    request("/api/auth/logout", {
      method: "POST",
    }),
  getMe: () =>
    request("/api/auth/me", {
      method: "GET",
    }),

  // Catalogue endpoints
  getItems: (params = {}) => {
    const query = new URLSearchParams();
    if (params.include_archived) query.set("include_archived", "true");
    if (params.archived) query.set("archived", "true");
    const qs = query.toString();
    return request(qs ? `/api/items?${qs}` : "/api/items", { method: "GET" });
  },
  getItem: (itemId) => request(`/api/items/${itemId}`, { method: "GET" }),
  createItem: (itemData) =>
    request("/api/items", {
      method: "POST",
      body: JSON.stringify(itemData),
    }),
  updateItem: (itemId, itemData) =>
    request(`/api/items/${itemId}`, {
      method: "PATCH",
      body: JSON.stringify(itemData),
    }),
  archiveItem: (itemId) =>
    request(`/api/items/${itemId}/archive`, {
      method: "POST",
    }),
  restoreItem: (itemId) =>
    request(`/api/items/${itemId}/restore`, {
      method: "POST",
    }),
  getItemLoans: (itemId) => request(`/api/items/${itemId}/loans`, { method: "GET" }),

  // Loan endpoints
  getLoans: (params = {}) => {
    const query = new URLSearchParams();
    if (params.page) query.set("page", params.page);
    if (params.page_size) query.set("page_size", params.page_size);
    if (params.status) query.set("status", params.status);
    if (params.search) query.set("search", params.search);
    if (params.item_id) query.set("item_id", params.item_id);
    if (params.borrower_id) query.set("borrower_id", params.borrower_id);
    if (params.sort_by) query.set("sort_by", params.sort_by);
    if (params.sort_order) query.set("sort_order", params.sort_order);
    const qs = query.toString();
    return request(qs ? `/api/loans?${qs}` : "/api/loans", { method: "GET" });
  },
  getLoan: (loanId) => request(`/api/loans/${loanId}`, { method: "GET" }),
  getLoanTimeline: (loanId) => request(`/api/loans/${loanId}/timeline`, { method: "GET" }),
  requestLoan: (data) =>
    request("/api/loans", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  issueLoan: (loanId, data) =>
    request(`/api/loans/${loanId}/issue`, {
      method: "POST",
      body: JSON.stringify(data),
    }),
  returnLoan: (loanId, data = {}) =>
    request(`/api/loans/${loanId}/return`, {
      method: "POST",
      body: JSON.stringify(data),
    }),
  markLoanLost: (loanId, data = {}) =>
    request(`/api/loans/${loanId}/lost`, {
      method: "POST",
      body: JSON.stringify(data),
    }),
  createDirectLoan: (data) =>
    request("/api/loans/direct", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  // Custodian management endpoints
  getCustodians: () => request("/api/custodians", { method: "GET" }),
  getCustodianItems: (custodianId) =>
    request(`/api/custodians/${custodianId}/items`, { method: "GET" }),
  getItemCustodians: (itemId) =>
    request(`/api/items/${itemId}/custodians`, { method: "GET" }),
  assignItemCustodian: (itemId, userId) =>
    request(`/api/items/${itemId}/custodians`, {
      method: "POST",
      body: JSON.stringify({ user_id: userId }),
    }),
  removeItemCustodian: (itemId, custodianId) =>
    request(`/api/items/${itemId}/custodians/${custodianId}`, {
      method: "DELETE",
    }),

  // CSV operations & Bulk actions
  importItemsCsv: (formData) =>
    request("/api/items/import", {
      method: "POST",
      body: formData,
    }),
  exportLoansCsv: async () => {
    const response = await fetch("/api/loans/export", {
      method: "GET",
      credentials: "include",
    });
    if (!response.ok) {
      let errorMsg = `Export failed: ${response.status} ${response.statusText}`;
      try {
        const errJson = await response.json();
        if (errJson && errJson.message) errorMsg = errJson.message;
      } catch {}
      throw new ApiError(errorMsg, response.status);
    }
    const blob = await response.blob();
    let filename = "issued_loans_export.csv";
    const disposition = response.headers.get("content-disposition");
    if (disposition && disposition.includes("filename=")) {
      const match = disposition.match(/filename="?([^";]+)"?/);
      if (match && match[1]) {
        filename = match[1];
      }
    }
    return { blob, filename };
  },
  bulkReturnLoans: (data) =>
    request("/api/loans/bulk-return", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  // Overdue alerts endpoints
  getOverdueAlerts: () => request("/api/alerts/overdue", { method: "GET" }),
  getOverdueAlertsCount: () => request("/api/alerts/overdue/count", { method: "GET" }),
  dismissOverdueAlert: (loanId) =>
    request(`/api/alerts/overdue/${loanId}/dismiss`, { method: "POST" }),

  // Dashboard analytics endpoints
  getDashboardKpis: () => request("/api/dashboard/kpis", { method: "GET" }),
  getDashboardBreakdowns: () => request("/api/dashboard/breakdowns", { method: "GET" }),
  getDashboardReturnTrends: () => request("/api/dashboard/return-trends", { method: "GET" }),
};
