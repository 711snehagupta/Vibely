import { apiRequest } from "./client.js";

export const createConversation = (data) =>
  apiRequest("/api/v1/conversations", { method: "POST", body: data });
export const getMyConversations = (page = 1, page_size = 20) =>
  apiRequest("/api/v1/conversations/me", { query: { page, page_size } });
export const getConversationById = (conversationId) =>
  apiRequest(`/api/v1/conversations/${encodeURIComponent(conversationId)}`);
export const updateConversationName = (conversationId, data) =>
  apiRequest(`/api/v1/conversations/${encodeURIComponent(conversationId)}`, {
    method: "PATCH",
    body: data,
  });
export const deleteConversation = (conversationId) =>
  apiRequest(`/api/v1/conversations/${encodeURIComponent(conversationId)}`, {
    method: "DELETE",
  });
// This is the Conversations module's /leave route.
export const leaveConversation = (conversationId) =>
  apiRequest(`/api/v1/conversations/${encodeURIComponent(conversationId)}/leave`, {
    method: "POST",
  });

export const markConversationAsRead = (conversationId) =>
  apiRequest(
    `/api/v1/conversations/${encodeURIComponent(conversationId)}/read`,
    {
      method: "POST",
    }
  );
