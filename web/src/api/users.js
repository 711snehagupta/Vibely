import { apiRequest } from "./client.js";

export const getMyProfile = () => apiRequest("/api/v1/users/me");
export const updateMyProfile = (data) =>
  apiRequest("/api/v1/users/me", { method: "PATCH", body: data });
export const searchUsers = (q, page = 1, page_size = 20) =>
  apiRequest("/api/v1/users/search", { query: { q, page, page_size } });
export const getUserByUsername = (username) =>
  apiRequest(`/api/v1/users/username/${encodeURIComponent(username)}`);
export const listUsers = (page = 1, page_size = 20) =>
  apiRequest("/api/v1/users", { query: { page, page_size } });
export const getUserById = (userId) =>
  apiRequest(`/api/v1/users/${encodeURIComponent(userId)}`);
