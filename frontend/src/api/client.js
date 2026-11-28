/**
 * Lightweight native Fetch API client for Tallyo.
 * Uses relative API paths to communicate seamlessly in both development
 * (via Vite proxy) and production (Flask static serving).
 * Automatically includes credentials for session-based authentication.
 */

export class ApiError extends Error {
  constructor(message, status, data = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.data = data;
  }
}

async function request(endpoint, options = {}) {
  const defaultHeaders = {};

  // Attach Content-Type for JSON payloads unless sending FormData
  if (!(options.body instanceof FormData)) {
    defaultHeaders["Content-Type"] = "application/json";
  }

  const config = {
    ...options,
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
      "Unable to connect to the backend server. Please check your network or verify the backend is running.",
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

  if (!response.ok) {
    const errorMessage =
      (data && data.message) ||
      (data && data.error) ||
      `HTTP error ${response.status}: ${response.statusText}`;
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
  delete: (endpoint, options = {}) => request(endpoint, { ...options, method: "DELETE" }),
  getHealth: () => request("/api/health", { method: "GET" }),
};
