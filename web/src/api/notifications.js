import { apiRequest } from "./client.js";

export const getMyNotifications = (page = 1, page_size = 20) =>
  apiRequest("/api/v1/notifications/me", { query: { page, page_size } });
export const markAllNotificationsRead = () =>
  apiRequest("/api/v1/notifications/read-all", { method: "PATCH" });
export const getNotificationById = (notificationId) =>
  apiRequest(`/api/v1/notifications/${encodeURIComponent(notificationId)}`);
export const deleteNotification = (notificationId) =>
  apiRequest(`/api/v1/notifications/${encodeURIComponent(notificationId)}`, {
    method: "DELETE",
  });
export const markNotificationRead = (notificationId) =>
  apiRequest(`/api/v1/notifications/${encodeURIComponent(notificationId)}/read`, {
    method: "PATCH",
  });
