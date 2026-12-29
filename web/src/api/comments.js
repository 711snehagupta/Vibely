import { apiRequest } from "./client.js";

export const createComment = (data) =>
  apiRequest("/api/v1/comments", { method: "POST", body: data });
export const getPostComments = (postId, page = 1, page_size = 20) =>
  apiRequest(`/api/v1/comments/post/${encodeURIComponent(postId)}`, {
    query: { page, page_size },
  });
export const getCommentById = (commentId) =>
  apiRequest(`/api/v1/comments/${encodeURIComponent(commentId)}`);
export const updateComment = (commentId, data) =>
  apiRequest(`/api/v1/comments/${encodeURIComponent(commentId)}`, {
    method: "PATCH",
    body: data,
  });
export const deleteComment = (commentId) =>
  apiRequest(`/api/v1/comments/${encodeURIComponent(commentId)}`, {
    method: "DELETE",
  });
