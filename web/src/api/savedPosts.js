import { apiRequest } from "./client.js";

export const savePost = (postId) =>
  apiRequest("/api/v1/saved-posts", {
    method: "POST",
    body: { post_id: postId },
  });
export const getMySavedPosts = (page = 1, page_size = 20) =>
  apiRequest("/api/v1/saved-posts/me", { query: { page, page_size } });
export const getMySavedPost = (postId) =>
  apiRequest(`/api/v1/saved-posts/${encodeURIComponent(postId)}/me`);
export const unsavePost = (postId) =>
  apiRequest(`/api/v1/saved-posts/${encodeURIComponent(postId)}`, {
    method: "DELETE",
  });
