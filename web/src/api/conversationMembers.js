import { apiRequest } from "./client.js";

export const getConversationMembers = (conversationId, page = 1, page_size = 20) =>
  apiRequest(
    `/api/v1/conversations/${encodeURIComponent(conversationId)}/members`,
    { query: { page, page_size } }
  );
export const addConversationMember = (conversationId, userId) =>
  apiRequest(
    `/api/v1/conversations/${encodeURIComponent(conversationId)}/members`,
    { method: "POST", body: { user_id: userId } }
  );
export const getMyConversationMembership = (conversationId) =>
  apiRequest(
    `/api/v1/conversations/${encodeURIComponent(conversationId)}/members/me`
  );
export const getMyConversationMembershipStatus = (conversationId) =>
  apiRequest(
    `/api/v1/conversations/${encodeURIComponent(conversationId)}/members/status`
  );
export const getConversationMember = (conversationId, userId) =>
  apiRequest(
    `/api/v1/conversations/${encodeURIComponent(conversationId)}/members/${encodeURIComponent(userId)}`
  );
export const removeConversationMember = (conversationId, userId) =>
  apiRequest(
    `/api/v1/conversations/${encodeURIComponent(conversationId)}/members/${encodeURIComponent(userId)}`,
    { method: "DELETE" }
  );
// This is the Conversation Members module's /members/leave route.
export const leaveConversationAsMember = (conversationId) =>
  apiRequest(
    `/api/v1/conversations/${encodeURIComponent(conversationId)}/members/leave`,
    { method: "POST" }
  );
