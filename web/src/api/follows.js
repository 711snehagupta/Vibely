import { apiRequest } from "./client.js";

export const followUser = (followingId) =>
  apiRequest("/api/v1/follows", {
    method: "POST",
    body: { following_id: followingId },
  });
export const getFollowers = (userId, page = 1, page_size = 20) =>
  apiRequest(`/api/v1/follows/user/${encodeURIComponent(userId)}/followers`, {
    query: { page, page_size },
  });
export const getFollowing = (userId, page = 1, page_size = 20) =>
  apiRequest(`/api/v1/follows/user/${encodeURIComponent(userId)}/following`, {
    query: { page, page_size },
  });
export const getMyFollowStatus = (followingId) =>
  apiRequest(`/api/v1/follows/${encodeURIComponent(followingId)}/me`);
export const unfollowUser = (followingId) =>
  apiRequest(`/api/v1/follows/${encodeURIComponent(followingId)}`, {
    method: "DELETE",
  });
