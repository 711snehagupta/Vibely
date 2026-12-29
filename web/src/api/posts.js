import { apiRequest } from "./client.js";

export const createPost = (data) =>
  apiRequest("/api/v1/posts", { method: "POST", body: data });
export const getFeedPosts = (page = 1, page_size = 20) =>
  apiRequest("/api/v1/posts/feed", { query: { page, page_size } });
export const getUserPosts = (userId, page = 1, page_size = 20) =>
  apiRequest(`/api/v1/posts/user/${encodeURIComponent(userId)}`, {
    query: { page, page_size },
  });
export const getPostById = (postId) =>
  apiRequest(`/api/v1/posts/${encodeURIComponent(postId)}`);
export const updatePost = (postId, data) =>
  apiRequest(`/api/v1/posts/${encodeURIComponent(postId)}`, {
    method: "PATCH",
    body: data,
  });
export const deletePost = (postId) =>
  apiRequest(`/api/v1/posts/${encodeURIComponent(postId)}`, { method: "DELETE" });
export const archivePost = (postId) =>
  apiRequest(`/api/v1/posts/${encodeURIComponent(postId)}/archive`, {
    method: "POST",
  });
