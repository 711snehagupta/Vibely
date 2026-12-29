import { apiRequest } from "./client.js";

export const getApiInfo = () => apiRequest("/", { auth: false });
export const getHealth = () => apiRequest("/health", { auth: false });
