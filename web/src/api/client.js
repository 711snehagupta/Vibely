const configuredBaseUrl = import.meta.env.VITE_API_BASE_URL ?? "";
export const API_BASE_URL = configuredBaseUrl.replace(/\/+$/, "");
export const ACCESS_TOKEN_KEY = "vibely_access_token";

export function getAccessToken() {
  return localStorage.getItem(ACCESS_TOKEN_KEY);
}

export function setAccessToken(token) {
  if (token) localStorage.setItem(ACCESS_TOKEN_KEY, token);
}

export function clearAccessToken() {
  localStorage.removeItem(ACCESS_TOKEN_KEY);
}

function buildUrl(path, query) {
  const url = new URL(`${API_BASE_URL}${path}`, window.location.origin);
  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value !== undefined && value !== null && value !== "") {
        url.searchParams.set(key, String(value));
      }
    }
  }
  return url.toString();
}

function getErrorMessage(payload, status) {
  const detail = payload?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((item) => item?.msg || "Invalid request").join("; ");
  }
  if (typeof payload?.message === "string") return payload.message;
  return `Request failed (${status}). Please try again.`;
}

/** Shared fetch client for all Vibely REST API modules. */
export async function apiRequest(
  path,
  { method = "GET", body, query, auth = true, headers = {}, signal } = {}
) {
  const requestHeaders = {
    Accept: "application/json",
    ...headers,
  };

  const isFormData = typeof FormData !== "undefined" && body instanceof FormData;
  if (body !== undefined && !isFormData) {
    requestHeaders["Content-Type"] = "application/json";
  }

  const token = auth ? getAccessToken() : null;
  if (token) requestHeaders.Authorization = `Bearer ${token}`;

  let response;
  try {
    response = await fetch(buildUrl(path, query), {
      method,
      headers: requestHeaders,
      body: body === undefined ? undefined : isFormData ? body : JSON.stringify(body),
      signal,
    });
  } catch (error) {
    if (error?.name === "AbortError") throw error;
    throw new Error(
      "Cannot connect to Vibely backend. Check that FastAPI is running on http://127.0.0.1:8000."
    );
  }

  if (response.status === 204) {
    if (!response.ok) throw new Error(`Request failed (${response.status}).`);
    return null;
  }

  const contentType = response.headers.get("content-type") || "";
  const payload = contentType.includes("application/json")
    ? await response.json().catch(() => null)
    : await response.text().catch(() => "");

  if (!response.ok) {
    throw new Error(getErrorMessage(payload, response.status));
  }

  return payload;
}
