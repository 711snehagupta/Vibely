import { apiRequest, setAccessToken, clearAccessToken } from "./client.js";

export async function register(data) {
  return apiRequest("/api/v1/auth/register", {
    method: "POST",
    body: data,
    auth: false,
  });
}

export async function login(credentials) {
  const result = await apiRequest("/api/v1/auth/login", {
    method: "POST",
    body: credentials,
    auth: false,
  });
  setAccessToken(result.access_token);
  return result;
}

export function logout() {
  clearAccessToken();
}

export function forgotPassword(data) {
  return apiRequest("/api/v1/auth/forgot-password", {
    method: "POST",
    body: data,
    auth: false,
  });
}

export function resetPassword(data) {
  return apiRequest("/api/v1/auth/reset-password", {
    method: "POST",
    body: data,
    auth: false,
  });
}

export function getMe() {
  return apiRequest("/api/v1/auth/me");
}
