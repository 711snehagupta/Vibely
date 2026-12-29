import { apiRequest } from "./client.js";

const conversationPath = (conversationId) =>
  `/api/v1/conversations/${encodeURIComponent(conversationId)}/messages`;

export const sendMessage = (conversationId, data) =>
  apiRequest(conversationPath(conversationId), { method: "POST", body: data });
export const getConversationMessages = (
  conversationId,
  page = 1,
  page_size = 50
) =>
  apiRequest(conversationPath(conversationId), { query: { page, page_size } });
export const getLatestMessage = (conversationId) =>
  apiRequest(`${conversationPath(conversationId)}/latest`);
export const getMessageById = (conversationId, messageId) =>
  apiRequest(`${conversationPath(conversationId)}/${encodeURIComponent(messageId)}`);
export const updateMessage = (conversationId, messageId, data) =>
  apiRequest(`${conversationPath(conversationId)}/${encodeURIComponent(messageId)}`, {
    method: "PATCH",
    body: data,
  });
export const deleteMessage = (conversationId, messageId) =>
  apiRequest(`${conversationPath(conversationId)}/${encodeURIComponent(messageId)}`, {
    method: "DELETE",
  });
