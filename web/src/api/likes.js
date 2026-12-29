import { apiRequest } from "./client.js";

export const likePost = (postId) =>
  apiRequest("/api/v1/likes", { method: "POST", body: { post_id: postId } });
export const unlikePost = (postId) =>
  apiRequest(`/api/v1/likes/${encodeURIComponent(postId)}`, { method: "DELETE" });
export const getMyLike = (postId) =>
  apiRequest(`/api/v1/likes/${encodeURIComponent(postId)}/me`);
export const getPostLikes = (postId, page = 1, page_size = 20) =>
  apiRequest(`/api/v1/likes/post/${encodeURIComponent(postId)}`, {
    query: { page, page_size },
  });
