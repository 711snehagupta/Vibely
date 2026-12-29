import { useCallback, useEffect, useRef, useState } from "react";
import {
  usersAPI,
  postsAPI,
  likesAPI,
  commentsAPI,
  followsAPI,
  conversationsAPI,
  notificationsAPI,
  apiRequest,
} from "./api";
import { clearAccessToken } from "./api/client.js";
import "./Home.css";
import "./HomeNavigation.css";
import FindPeople from "./findpeople.jsx";
import Messages from "./messages.jsx";

function initials(user) {
  const value = user?.full_name || user?.username || "V";
  return value.trim().slice(0, 1).toUpperCase();
}

function formatDate(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

function isAuthError(error) {
  return /\b(401|403)\b/.test(error?.message || "");
}

export default function Home({ onLogout }) {
  const [profile, setProfile] = useState(null);
  const [posts, setPosts] = useState([]);
  const [myPosts, setMyPosts] = useState([]);
  const [myPostsLoading, setMyPostsLoading] = useState(false);
  const [selectedProfilePost, setSelectedProfilePost] = useState(null);

  useEffect(() => {
    if (!selectedProfilePost?.id) return;
    const frame = window.requestAnimationFrame(() => {
      document
        .getElementById(`profile-view-post-${selectedProfilePost.id}`)
        ?.scrollIntoView({ block: "start", behavior: "auto" });
    });
    return () => window.cancelAnimationFrame(frame);
  }, [selectedProfilePost?.id]);
  const [followersCount, setFollowersCount] = useState(0);
  const [followingCount, setFollowingCount] = useState(0);
  const [myFollowers, setMyFollowers] = useState([]);
  const [myFollowing, setMyFollowing] = useState([]);
  const [viewedUserFollowers, setViewedUserFollowers] = useState([]);
  const [viewedUserFollowing, setViewedUserFollowing] = useState([]);
  const [connectionsModal, setConnectionsModal] = useState(null);
  const [connectionsLoading, setConnectionsLoading] = useState(false);
  const [connectionsError, setConnectionsError] = useState("");
  const [loading, setLoading] = useState(true);
  const [pageError, setPageError] = useState("");
  const [caption, setCaption] = useState("");
  const [selectedFile, setSelectedFile] = useState(null);
  const [selectedMediaType, setSelectedMediaType] = useState("image");
  const [previewUrl, setPreviewUrl] = useState("");
  const [publishing, setPublishing] = useState(false);
  const [uploadingMedia, setUploadingMedia] = useState(false);
  const imageInputRef = useRef(null);
  const videoInputRef = useRef(null);
  const [expandedComments, setExpandedComments] = useState({});
  const [commentsByPost, setCommentsByPost] = useState({});
  const [commentDrafts, setCommentDrafts] = useState({});
  const [commentLoading, setCommentLoading] = useState({});
  const [commentSending, setCommentSending] = useState({});
  const [commentDeleting, setCommentDeleting] = useState({});
  const [likeBusy, setLikeBusy] = useState({});
  const [likesByPost, setLikesByPost] = useState({});
  const [commentCounts, setCommentCounts] = useState({});
  const [likesLoading, setLikesLoading] = useState({});
  const [showLikesForPost, setShowLikesForPost] = useState(null);
  const [activePage, setActivePage] = useState("home");
  const [unreadMessagesCount, setUnreadMessagesCount] = useState(0);
  const [notifications, setNotifications] = useState([]);
  const [unreadNotificationsCount, setUnreadNotificationsCount] = useState(0);
  const [notificationsLoading, setNotificationsLoading] = useState(false);
  const [notificationsError, setNotificationsError] = useState("");
  const [notificationActionBusy, setNotificationActionBusy] = useState({});
  const [viewedUser, setViewedUser] = useState(null);
  const [viewedUserPosts, setViewedUserPosts] = useState([]);
  const [viewedUserFollowersCount, setViewedUserFollowersCount] = useState(0);
  const [viewedUserFollowingCount, setViewedUserFollowingCount] = useState(0);
  const [viewedUserIsFollowing, setViewedUserIsFollowing] = useState(false);
  const [viewedUserFollowsMe, setViewedUserFollowsMe] = useState(false);
  const [viewedUserFollowBusy, setViewedUserFollowBusy] = useState(false);
  const [viewedUserLoading, setViewedUserLoading] = useState(false);
  const [viewedUserError, setViewedUserError] = useState("");
  const [profileReturnPage, setProfileReturnPage] = useState("notifications");
  const [settingsOpen, setSettingsOpen] = useState(false);
  const settingsMenuRef = useRef(null);
  const [theme, setTheme] = useState(() => localStorage.getItem("vibely-theme") || "dark");

  useEffect(() => {
    if (!settingsOpen) return undefined;

    const handleOutsidePointer = (event) => {
      if (
        settingsMenuRef.current &&
        !settingsMenuRef.current.contains(event.target)
      ) {
        setSettingsOpen(false);
      }
    };

    const handleEscape = (event) => {
      if (event.key === "Escape") setSettingsOpen(false);
    };

    document.addEventListener("pointerdown", handleOutsidePointer);
    document.addEventListener("keydown", handleEscape);

    return () => {
      document.removeEventListener("pointerdown", handleOutsidePointer);
      document.removeEventListener("keydown", handleEscape);
    };
  }, [settingsOpen]);

  useEffect(() => {
    localStorage.setItem("vibely-theme", theme);
  }, [theme]);

  // Profile editing state
  const [showProfileEditor, setShowProfileEditor] = useState(false);
  const [profileForm, setProfileForm] = useState({
    full_name: "",
    username: "",
    bio: "",
  });
  const [profileImageFile, setProfileImageFile] = useState(null);
  const [profileImagePreview, setProfileImagePreview] = useState("");
  const [profileSaving, setProfileSaving] = useState(false);
  const [profileSaveError, setProfileSaveError] = useState("");
  const profileImageInputRef = useRef(null);

  const loadAllConnections = async (request, collectionKey) => {
    const firstPage = await request(1, 100);
    const items = firstPage?.[collectionKey] || [];
    const total = Number(firstPage?.total) || items.length;
    const pageCount = Math.ceil(total / 100);
    if (pageCount <= 1) return items;

    const remaining = await Promise.all(
      Array.from({ length: pageCount - 1 }, (_, index) =>
        request(index + 2, 100)
      )
    );
    return items.concat(...remaining.map((page) => page?.[collectionKey] || []));
  };

  const hydratePostCounts = async (items) => {
    return Promise.all((items || []).map(async (post) => {
      const [myLikeResult, likesResult, commentsResult] = await Promise.allSettled([
        likesAPI.getMyLike(post.id),
        likesAPI.getPostLikes(post.id, 1, 100),
        commentsAPI.getPostComments(post.id, 1, 1),
      ]);

      const likesData = likesResult.status === "fulfilled" ? likesResult.value : {};
      const commentsData = commentsResult.status === "fulfilled" ? commentsResult.value : {};
      const likesList = likesData?.likes || likesData?.items || [];
      const commentsList = commentsData?.comments || commentsData?.items || [];

      const likeCount = Number(
        likesData?.total ??
        likesData?.total_count ??
        likesData?.count ??
        post.like_count ??
        post.likes_count ??
        post.likeCount ??
        likesList.length
      );

      const commentCount = Number(
        commentsData?.total ??
        commentsData?.total_count ??
        commentsData?.count ??
        post.comment_count ??
        post.comments_count ??
        post.commentCount ??
        commentsList.length
      );

      setCommentCounts((current) => ({ ...current, [post.id]: commentCount }));

      return {
        ...post,
        likedByMe: myLikeResult.status === "fulfilled",
        likeCount: Number.isFinite(likeCount) ? likeCount : 0,
        commentCount: Number.isFinite(commentCount) ? commentCount : 0,
      };
    }));
  };

  const loadFeed = useCallback(async () => {
    setLoading(true);
    setPageError("");

    try {
      const [me, feed] = await Promise.all([
        usersAPI.getMyProfile(),
        postsAPI.getFeedPosts(1, 20),
      ]);

      setProfile(me);
      const rawPosts = feed?.posts || [];

      const hydratedPosts = await hydratePostCounts(rawPosts);

      setPosts(hydratedPosts);

      const [followersResult, followingResult] = await Promise.allSettled([
        loadAllConnections(
          (page, limit) => followsAPI.getFollowers(me.id, page, limit),
          "followers"
        ),
        loadAllConnections(
          (page, limit) => followsAPI.getFollowing(me.id, page, limit),
          "following"
        ),
      ]);
      if (followersResult.status === "fulfilled") {
        setMyFollowers(followersResult.value);
        setFollowersCount(followersResult.value.length);
      }
      if (followingResult.status === "fulfilled") {
        setMyFollowing(followingResult.value);
        setFollowingCount(followingResult.value.length);
      }
    } catch (error) {
      if (isAuthError(error)) {
        clearAccessToken();
        onLogout();
        return;
      }
      setPageError(error.message || "Unable to load your Vibely feed.");
    } finally {
      setLoading(false);
    }
  }, [onLogout]);

  useEffect(() => {
    loadFeed();
  }, [loadFeed]);

  useEffect(() => {
    if (!profile?.id || activePage === "messages") return undefined;

    let cancelled = false;
    const refreshUnreadMessages = async () => {
      try {
        const result = await conversationsAPI.getMyConversations(1, 50);
        if (cancelled) return;
        const total = (result?.conversations || []).reduce(
          (sum, conversation) => sum + Math.max(0, Number(conversation.unread_count) || 0),
          0
        );
        setUnreadMessagesCount(total);
      } catch {
        // Keep the last known badge count if a background refresh temporarily fails.
      }
    };

    refreshUnreadMessages();
    const timer = window.setInterval(refreshUnreadMessages, 5000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [profile?.id, activePage]);

  const loadNotifications = useCallback(async (showLoading = false) => {
    if (showLoading) setNotificationsLoading(true);

    try {
      const result = await notificationsAPI.getMyNotifications(1, 50);
      const items = Array.isArray(result)
        ? result
        : result?.notifications || result?.items || [];

      setNotifications(items);
      setUnreadNotificationsCount(
        Number(result?.unread_count ?? items.filter((item) => !item.is_read).length) || 0
      );
      setNotificationsError("");
    } catch (error) {
      if (showLoading) {
        setNotificationsError(error.message || "Unable to load notifications.");
      }
    } finally {
      if (showLoading) setNotificationsLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!profile?.id) return undefined;

    loadNotifications(false);
    const timer = window.setInterval(() => loadNotifications(false), 10000);

    return () => window.clearInterval(timer);
  }, [profile?.id, loadNotifications]);

  const openNotifications = async () => {
    setActivePage("notifications");

    // Opening the Notifications page clears the unread badge.
    // Persist the read state on the server so the count does not return on refresh.
    if (unreadNotificationsCount > 0) {
      try {
        await notificationsAPI.markAllNotificationsRead();
        setNotifications((current) =>
          current.map((item) => ({ ...item, is_read: true }))
        );
        setUnreadNotificationsCount(0);
        setNotificationsError("");
      } catch (error) {
        setNotificationsError(
          error.message || "Unable to mark notifications as read."
        );
      }
    }

    await loadNotifications(true);
  };

  const handleMarkNotificationRead = async (notification) => {
    if (!notification?.id || notification.is_read || notificationActionBusy[notification.id]) {
      return;
    }

    setNotificationActionBusy((current) => ({ ...current, [notification.id]: true }));
    try {
      await notificationsAPI.markNotificationRead(notification.id);
      setNotifications((current) =>
        current.map((item) =>
          item.id === notification.id ? { ...item, is_read: true } : item
        )
      );
      setUnreadNotificationsCount((count) => Math.max(0, count - 1));
    } catch (error) {
      setNotificationsError(error.message || "Unable to mark notification as read.");
    } finally {
      setNotificationActionBusy((current) => ({ ...current, [notification.id]: false }));
    }
  };

  const handleMarkAllNotificationsRead = async () => {
    if (unreadNotificationsCount === 0) return;

    try {
      await notificationsAPI.markAllNotificationsRead();
      setNotifications((current) => current.map((item) => ({ ...item, is_read: true })));
      setUnreadNotificationsCount(0);
      setNotificationsError("");
    } catch (error) {
      setNotificationsError(error.message || "Unable to mark all notifications as read.");
    }
  };

  const handleDeleteNotification = async (notificationId) => {
    if (!notificationId || notificationActionBusy[notificationId]) return;

    const notification = notifications.find((item) => item.id === notificationId);
    setNotificationActionBusy((current) => ({ ...current, [notificationId]: true }));

    try {
      await notificationsAPI.deleteNotification(notificationId);
      setNotifications((current) => current.filter((item) => item.id !== notificationId));
      if (notification && !notification.is_read) {
        setUnreadNotificationsCount((count) => Math.max(0, count - 1));
      }
    } catch (error) {
      setNotificationsError(error.message || "Unable to delete notification.");
    } finally {
      setNotificationActionBusy((current) => ({ ...current, [notificationId]: false }));
    }
  };

  const openUserProfile = async (userId, returnPage = activePage) => {
    if (!userId || userId === profile?.id) {
      if (userId === profile?.id) setActivePage("profile");
      return;
    }

    setProfileReturnPage(returnPage);
    setViewedUserLoading(true);
    setViewedUserError("");
    setViewedUser(null);
    setViewedUserPosts([]);
    setActivePage("user-profile");

    try {
      const [
        userResult,
        postsResult,
        followersResult,
        followingResult,
        myFollowResult,
      ] = await Promise.allSettled([
        usersAPI.getUserById(userId),
        postsAPI.getUserPosts(userId, 1, 100),
        loadAllConnections(
          (page, limit) => followsAPI.getFollowers(userId, page, limit),
          "followers"
        ),
        loadAllConnections(
          (page, limit) => followsAPI.getFollowing(userId, page, limit),
          "following"
        ),
        followsAPI.getMyFollowStatus(userId),
      ]);

      if (userResult.status !== "fulfilled") {
        throw userResult.reason || new Error("Unable to load this profile.");
      }

      setViewedUser(userResult.value);
      const userPosts = postsResult.status === "fulfilled"
        ? postsResult.value?.posts || []
        : [];
      setViewedUserPosts(await hydratePostCounts(userPosts));
      const loadedFollowers =
        followersResult.status === "fulfilled" ? followersResult.value : [];
      const loadedFollowing =
        followingResult.status === "fulfilled" ? followingResult.value : [];
      setViewedUserFollowers(loadedFollowers);
      setViewedUserFollowing(loadedFollowing);
      setViewedUserFollowersCount(loadedFollowers.length);
      setViewedUserFollowingCount(loadedFollowing.length);
      setViewedUserIsFollowing(myFollowResult.status === "fulfilled");

      // Check whether this profile follows the currently logged-in user.
      // The followers endpoint returns entries shaped as { follower: { id, ... } }.
      const followsMe = loadedFollowers.some(
        (item) => item?.follower?.id === profile?.id ||
          item?.follower_id === profile?.id ||
          item?.id === profile?.id
      );
      setViewedUserFollowsMe(followsMe);

      if (postsResult.status === "rejected") {
        setViewedUserError("Profile loaded, but their posts could not be loaded.");
      }
    } catch (error) {
      setViewedUserError(error.message || "Unable to load this profile.");
    } finally {
      setViewedUserLoading(false);
    }
  };

  const handleViewedUserFollow = async () => {
    if (!viewedUser?.id || viewedUserFollowBusy) return;

    setViewedUserFollowBusy(true);
    setViewedUserError("");
    try {
      if (viewedUserIsFollowing) {
        await followsAPI.unfollowUser(viewedUser.id);
        setViewedUserIsFollowing(false);
        setViewedUserFollowersCount((count) => Math.max(0, count - 1));
      } else {
        await followsAPI.followUser(viewedUser.id);
        setViewedUserIsFollowing(true);
        setViewedUserFollowersCount((count) => count + 1);
      }
    } catch (error) {
      setViewedUserError(error.message || "Unable to update follow status.");
    } finally {
      setViewedUserFollowBusy(false);
    }
  };

  const handleOpenNotification = async (notification) => {
    await handleMarkNotificationRead(notification);

    if (notification?.post_id) {
      setActivePage("home");
      window.setTimeout(() => {
        document.getElementById(`post-${notification.post_id}`)?.scrollIntoView({
          behavior: "smooth",
          block: "center",
        });
      }, 100);
    } else if (notification?.type === "follow" && notification?.actor_user_id) {
      await openUserProfile(notification.actor_user_id, "notifications");
    }
  };

  const loadMyPosts = useCallback(async () => {
    if (!profile?.id) return;

    setMyPostsLoading(true);
    try {
      const result = await postsAPI.getUserPosts(profile.id, 1, 100);
      const hydratedPosts = await hydratePostCounts(result?.posts || []);
      setMyPosts(hydratedPosts);
    } catch (error) {
      setPageError(error.message || "Unable to load your profile posts.");
    } finally {
      setMyPostsLoading(false);
    }
  }, [profile?.id]);

  useEffect(() => {
    if (activePage === "profile") {
      loadMyPosts();
    }
  }, [activePage, loadMyPosts]);

  const openProfileEditor = () => {
    setProfileForm({
      full_name: profile?.full_name || "",
      username: profile?.username || "",
      bio: profile?.bio || "",
    });
    setProfileImageFile(null);
    setProfileImagePreview(profile?.profile_picture || "");
    setProfileSaveError("");
    setShowProfileEditor(true);
  };

  const closeProfileEditor = () => {
    setShowProfileEditor(false);
    setProfileImageFile(null);
    setProfileImagePreview("");
    setProfileSaveError("");
  };

  const handleProfileImageSelect = (event) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;

    const allowedTypes = ["image/jpeg", "image/png", "image/webp", "image/gif"];
    if (!allowedTypes.includes(file.type)) {
      setProfileSaveError("Choose a JPG, PNG, WEBP or GIF profile photo.");
      return;
    }

    if (file.size > 10 * 1024 * 1024) {
      setProfileSaveError("Profile photo size must be 10 MB or less.");
      return;
    }

    setProfileImageFile(file);
    setProfileImagePreview(URL.createObjectURL(file));
    setProfileSaveError("");
  };

  useEffect(() => {
    return () => {
      if (profileImagePreview.startsWith("blob:")) {
        URL.revokeObjectURL(profileImagePreview);
      }
    };
  }, [profileImagePreview]);

  const handleSaveProfile = async (event) => {
    event.preventDefault();
    if (profileSaving) return;

    const fullName = profileForm.full_name.trim();
    const username = profileForm.username.trim();
    const bio = profileForm.bio.trim();

    if (username.length < 3 || username.length > 30) {
      setProfileSaveError("Username must be between 3 and 30 characters.");
      return;
    }
    if (fullName.length > 100) {
      setProfileSaveError("Full name must be 100 characters or less.");
      return;
    }
    if (bio.length > 500) {
      setProfileSaveError("Bio must be 500 characters or less.");
      return;
    }

    setProfileSaving(true);
    setProfileSaveError("");

    try {
      let profilePictureUrl = profile?.profile_picture || null;

      if (profileImageFile) {
        const formData = new FormData();
        formData.append("file", profileImageFile);
        const uploaded = await apiRequest("/api/v1/media/upload", {
          method: "POST",
          body: formData,
        });
        profilePictureUrl = uploaded?.media_url || null;
        if (!profilePictureUrl) {
          throw new Error("Profile photo upload did not return a media URL.");
        }
      }

      const updatePayload = {
        full_name: fullName || null,
        username,
        bio: bio || null,
      };

      if (profileImageFile) {
        updatePayload.profile_picture = profilePictureUrl;
      }

      const updatedProfile = await usersAPI.updateMyProfile(updatePayload);
      setProfile(updatedProfile);
      closeProfileEditor();
    } catch (error) {
      setProfileSaveError(error.message || "Unable to update your profile.");
    } finally {
      setProfileSaving(false);
    }
  };

  const handleSelectMedia = (event, mediaKind) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;

    const allowedTypes = mediaKind === "image"
      ? ["image/jpeg", "image/png", "image/webp", "image/gif"]
      : ["video/mp4", "video/webm", "video/quicktime"];
    const maxSize = mediaKind === "image" ? 10 * 1024 * 1024 : 100 * 1024 * 1024;

    if (!allowedTypes.includes(file.type)) {
      setPageError(
        mediaKind === "image"
          ? "Choose a JPG, PNG, WEBP or GIF image."
          : "Choose an MP4, WEBM or MOV video."
      );
      return;
    }

    if (file.size > maxSize) {
      setPageError(
        mediaKind === "image"
          ? "Image size must be 10 MB or less."
          : "Video size must be 100 MB or less."
      );
      return;
    }

    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setSelectedFile(file);
    setSelectedMediaType(mediaKind);
    setPreviewUrl(URL.createObjectURL(file));
    setPageError("");
  };

  const handleRemoveMedia = () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setSelectedFile(null);
    setPreviewUrl("");
    setSelectedMediaType("image");
    if (imageInputRef.current) imageInputRef.current.value = "";
    if (videoInputRef.current) videoInputRef.current.value = "";
  };

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  const handleCreatePost = async (event) => {
    event.preventDefault();
    const cleanCaption = caption.trim();

    if (!cleanCaption && !selectedFile) {
      setPageError("Write a caption or add a photo/video before posting.");
      return;
    }

    setPublishing(true);
    setPageError("");
    try {
      let uploadedMedia = null;

      if (selectedFile) {
        setUploadingMedia(true);
        const formData = new FormData();
        formData.append("file", selectedFile);
        uploadedMedia = await apiRequest("/api/v1/media/upload", {
          method: "POST",
          body: formData,
        });
        setUploadingMedia(false);
      }

      const created = await postsAPI.createPost({
        caption: cleanCaption || null,
        media_url: uploadedMedia?.media_url || null,
        media_type: uploadedMedia?.media_type || null,
      });
      setPosts((current) => [
        { ...created, likedByMe: false, likeCount: 0 },
        ...current,
      ]);
      setMyPosts((current) => [created, ...current]);
      setCaption("");
      handleRemoveMedia();
    } catch (error) {
      setPageError(error.message || "Unable to publish this post.");
    } finally {
      setPublishing(false);
      setUploadingMedia(false);
    }
  };

  const handleToggleLike = async (post) => {
    if (likeBusy[post.id]) return;
    setLikeBusy((current) => ({ ...current, [post.id]: true }));
    setPageError("");

    try {
      const wasLiked = Boolean(post.likedByMe);
      if (wasLiked) {
        await likesAPI.unlikePost(post.id);
      } else {
        await likesAPI.likePost(post.id);
      }

      const updatePost = (item) =>
        item.id === post.id
          ? {
              ...item,
              likedByMe: !wasLiked,
              likeCount: Math.max(
                0,
                (Number(item.likeCount ?? item.like_count ?? item.likes_count) || 0) +
                  (wasLiked ? -1 : 1)
              ),
            }
          : item;

      setPosts((current) => current.map(updatePost));
      setMyPosts((current) => current.map(updatePost));
      setViewedUserPosts((current) => current.map(updatePost));
      setSelectedProfilePost((current) =>
        current?.id === post.id ? updatePost(current) : current
      );

      // Keep the liker list in sync immediately, including when it was
      // previously opened and cached before the current user liked the post.
      setLikesByPost((current) => {
        const existing = current[post.id] || [];
        const withoutMe = existing.filter((entry) => {
          const person = entry?.user || entry?.liker || entry?.author || entry;
          return person?.id !== profile?.id &&
            entry?.user_id !== profile?.id &&
            entry?.liker_id !== profile?.id;
        });

        if (wasLiked || !profile?.id) {
          return { ...current, [post.id]: withoutMe };
        }

        return {
          ...current,
          [post.id]: [...withoutMe, { user: profile, user_id: profile.id }],
        };
      });
    } catch (error) {
      setPageError(error.message || "Unable to update like.");
    } finally {
      setLikeBusy((current) => ({ ...current, [post.id]: false }));
    }
  };

  const handleShowLikes = async (postId) => {
    setShowLikesForPost(postId);
    if (likesByPost[postId]) return;

    setLikesLoading((current) => ({ ...current, [postId]: true }));
    try {
      const result = await likesAPI.getPostLikes(postId, 1, 100);
      const entries =
        result?.likes ||
        result?.users ||
        result?.likers ||
        result?.items ||
        result?.data?.likes ||
        result?.data?.users ||
        (Array.isArray(result?.data) ? result.data : []);
      setLikesByPost((current) => {
        const optimistic = current[postId] || [];
        const merged = [...entries];
        optimistic.forEach((entry) => {
          const person = entry?.user || entry?.liker || entry?.author || entry;
          const id = person?.id || entry?.user_id || entry?.liker_id;
          if (id && !merged.some((item) => {
            const itemPerson = item?.user || item?.liker || item?.author || item;
            return (itemPerson?.id || item?.user_id || item?.liker_id) === id;
          })) {
            merged.push(entry);
          }
        });
        return { ...current, [postId]: merged };
      });
    } catch (error) {
      setPageError(error.message || "Unable to load likes.");
      setShowLikesForPost(null);
    } finally {
      setLikesLoading((current) => ({ ...current, [postId]: false }));
    }
  };

  const handleToggleComments = async (postId) => {
    const willOpen = !expandedComments[postId];
    setExpandedComments((current) => ({ ...current, [postId]: willOpen }));

    if (!willOpen || commentsByPost[postId]) return;

    setCommentLoading((current) => ({ ...current, [postId]: true }));
    try {
      const result = await commentsAPI.getPostComments(postId, 1, 50);
      setCommentsByPost((current) => ({
        ...current,
        [postId]: result?.comments || [],
      }));
    } catch (error) {
      setPageError(error.message || "Unable to load comments.");
      setExpandedComments((current) => ({ ...current, [postId]: false }));
    } finally {
      setCommentLoading((current) => ({ ...current, [postId]: false }));
    }
  };

  const handleAddComment = async (event, postId) => {
    event.preventDefault();
    const content = (commentDrafts[postId] || "").trim();
    if (!content || commentSending[postId]) return;

    setCommentSending((current) => ({ ...current, [postId]: true }));
    try {
      const created = await commentsAPI.createComment({
        post_id: postId,
        content,
      });
      setCommentsByPost((current) => ({
        ...current,
        [postId]: [...(current[postId] || []), created],
      }));
      setCommentDrafts((current) => ({ ...current, [postId]: "" }));
      setCommentCounts((current) => ({
        ...current,
        [postId]: (current[postId] ?? commentsByPost[postId]?.length ?? 0) + 1,
      }));
    } catch (error) {
      setPageError(error.message || "Unable to add comment.");
    } finally {
      setCommentSending((current) => ({ ...current, [postId]: false }));
    }
  };

  const handleDeleteComment = async (postId, comment) => {
    const isOwnComment =
      comment.user_id === profile?.id || comment.author?.id === profile?.id;

    if (!isOwnComment) {
      setPageError("You can delete only your own comments.");
      return;
    }

    if (commentDeleting[comment.id]) return;
    const confirmed = window.confirm("Delete this comment?");
    if (!confirmed) return;

    setCommentDeleting((current) => ({ ...current, [comment.id]: true }));
    setPageError("");

    try {
      await commentsAPI.deleteComment(comment.id);
      setCommentsByPost((current) => ({
        ...current,
        [postId]: (current[postId] || []).filter(
          (item) => item.id !== comment.id
        ),
      }));
      setCommentCounts((current) => ({
        ...current,
        [postId]: Math.max(0, (current[postId] ?? commentsByPost[postId]?.length ?? 1) - 1),
      }));
    } catch (error) {
      setPageError(error.message || "Unable to delete comment.");
    } finally {
      setCommentDeleting((current) => ({
        ...current,
        [comment.id]: false,
      }));
    }
  };

  const handleSharePost = async (post) => {
    const shareUrl = `${window.location.origin}${window.location.pathname}#post-${post.id}`;
    const shareData = {
      title: "Vibely post",
      text: post.caption || "Check out this post on Vibely",
      url: shareUrl,
    };

    try {
      if (navigator.share) {
        await navigator.share(shareData);
      } else if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(shareUrl);
        window.alert("Post link copied to clipboard.");
      } else {
        window.prompt("Copy this post link:", shareUrl);
      }
    } catch (error) {
      if (error?.name !== "AbortError") {
        setPageError("Unable to share this post.");
      }
    }
  };

  const handleDeletePost = async (postId) => {
    const confirmed = window.confirm("Delete this post permanently?");
    if (!confirmed) return;

    try {
      await postsAPI.deletePost(postId);
      setPosts((current) => current.filter((post) => post.id !== postId));
      setMyPosts((current) => current.filter((post) => post.id !== postId));
      setViewedUserPosts((current) => current.filter((post) => post.id !== postId));
      setSelectedProfilePost((current) => current?.id === postId ? null : current);
    } catch (error) {
      setPageError(error.message || "Unable to delete post.");
    }
  };

  const handleDeactivateAccount = async () => {
    const confirmed = window.confirm(
      "Temporarily deactivate your Vibely account? Your profile and content will be hidden until you log in again."
    );
    if (!confirmed) return;

    setPageError("");
    try {
      await apiRequest("/api/v1/users/me/deactivate", { method: "POST" });
      clearAccessToken();
      onLogout();
    } catch (error) {
      setPageError(error.message || "Unable to deactivate your account.");
    }
  };

  const handlePermanentlyDeleteAccount = async () => {
    const confirmed = window.confirm(
      "This will permanently delete your Vibely account and associated data. This action cannot be undone. Continue?"
    );
    if (!confirmed) return;

    const confirmationText = window.prompt(
      "Type DELETE to permanently delete your account."
    );
    if (confirmationText !== "DELETE") {
      if (confirmationText !== null) {
        setPageError('Account deletion cancelled because "DELETE" was not entered exactly.');
      }
      return;
    }

    setPageError("");
    try {
      await apiRequest("/api/v1/users/me", { method: "DELETE" });
      clearAccessToken();
      onLogout();
    } catch (error) {
      setPageError(error.message || "Unable to permanently delete your account.");
    }
  };

  return (
    <main className={`vibely-home ${theme === "light" ? "theme-light" : ""}`}>
      <header className="home-header">
        <a className="home-brand" href="#top" aria-label="Vibely home">
          <span className="home-logo">V</span>
          <span>Vibely</span>
        </a>
        <div className="home-header-right">
          <span className="home-welcome">
            {profile?.full_name ? `Hi, ${profile.full_name}` : "Your social space"}
          </span>
          <button
            type="button"
            className="notification-bell-button"
            onClick={openNotifications}
            aria-label={`Notifications${unreadNotificationsCount > 0 ? `, ${unreadNotificationsCount} unread` : ""}`}
            aria-current={activePage === "notifications" ? "page" : undefined}
          >
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9" />
              <path d="M10 21h4" />
            </svg>
            {unreadNotificationsCount > 0 && (
              <span className="notification-count-badge">
                {unreadNotificationsCount > 99 ? "99+" : unreadNotificationsCount}
              </span>
            )}
          </button>
          <button
            className="home-theme-toggle"
            type="button"
            onClick={() => setTheme((current) => current === "dark" ? "light" : "dark")}
            aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
          >
            {theme === "dark" ? "☀ Light" : "☾ Dark"}
          </button>
          <div ref={settingsMenuRef} style={{ position: "relative" }}>
            <button
              className="home-logout"
              type="button"
              onClick={() => setSettingsOpen((open) => !open)}
              aria-label="Settings"
              aria-expanded={settingsOpen}
              title="Settings"
              style={{ display: "grid", placeItems: "center", width: 44, height: 42, padding: 0 }}
            >
              <span
                aria-hidden="true"
                style={{
                  display: "inline-block",
                  fontFamily: '"Segoe UI Symbol", "Arial Unicode MS", sans-serif',
                  fontSize: 23,
                  lineHeight: 1,
                  fontWeight: 400,
                  transform: "translateY(-1px)",
                }}
              >
                ⚙
              </span>
            </button>
            {settingsOpen && (
              <div
                role="menu"
                aria-label="Account settings"
                style={{
                  position: "absolute",
                  top: "calc(100% + 10px)",
                  right: 0,
                  zIndex: 30,
                  width: 240,
                  padding: 8,
                  border: "1px solid #694077",
                  borderRadius: 12,
                  background: theme === "light" ? "#fff" : "#160d20",
                  boxShadow: "0 14px 34px #0006",
                  display: "flex",
                  flexDirection: "column",
                  gap: 4,
                }}
              >
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => { setSettingsOpen(false); onLogout(); }}
                  style={{ width: "100%", textAlign: "left", padding: "11px 12px", border: 0, borderRadius: 8, background: "transparent", color: theme === "light" ? "#673477" : "#f1c5f1", cursor: "pointer", font: "inherit", fontSize: 13 }}
                >
                  Sign out
                </button>
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setSettingsOpen(false);
                    handleDeactivateAccount();
                  }}
                  style={{ width: "100%", textAlign: "left", padding: "11px 12px", border: 0, borderRadius: 8, background: "transparent", color: theme === "light" ? "#673477" : "#f1c5f1", cursor: "pointer", font: "inherit", fontSize: 13 }}
                >
                  Temporarily deactivate account
                </button>
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setSettingsOpen(false);
                    handlePermanentlyDeleteAccount();
                  }}
                  style={{ width: "100%", textAlign: "left", padding: "11px 12px", border: 0, borderRadius: 8, background: "transparent", color: "#e56b85", cursor: "pointer", font: "inherit", fontSize: 13 }}
                >
                  Permanently delete account
                </button>
              </div>
            )}
          </div>
        </div>
      </header>

      {pageError && activePage !== "people" && (
        <div className="page-error-wrap">
          <div className="home-error" role="alert">
            {pageError}
            <button type="button" onClick={() => setPageError("")}>×</button>
          </div>
        </div>
      )}

      {activePage === "people" ? (
        <FindPeople
          profile={profile}
          onOpenProfile={(userId) => openUserProfile(userId, "people")}
          onFollowingChange={(change) =>
            setFollowingCount((count) => Math.max(0, count + change))
          }
        />
      ) : activePage === "messages" ? (
        <Messages
          profile={profile}
          theme={theme}
          onOpenPeople={() => setActivePage("people")}
          onUnreadCountChange={setUnreadMessagesCount}
        />
      ) : activePage === "notifications" ? (
        <main className="notifications-page">
          <section className="notifications-panel home-panel">
            <button
              type="button"
              className="notifications-back-button"
              onClick={() => setActivePage("home")}
            >
              ← Back
            </button>
            <div className="notifications-heading">
              <div>
                <span className="feed-eyebrow">STAY CONNECTED</span>
                <h1>Notifications</h1>
                <p className="muted">
                  {unreadNotificationsCount > 0
                    ? `${unreadNotificationsCount} unread notification${unreadNotificationsCount === 1 ? "" : "s"}`
                    : "You're all caught up."}
                </p>
              </div>
              <div className="notifications-heading-actions">
                <button
                  type="button"
                  className="refresh-button"
                  onClick={() => loadNotifications(true)}
                  disabled={notificationsLoading}
                >
                  {notificationsLoading ? "Loading..." : "Refresh"}
                </button>
                <button
                  type="button"
                  className="notifications-mark-all"
                  onClick={handleMarkAllNotificationsRead}
                  disabled={unreadNotificationsCount === 0}
                >
                  Mark all as read
                </button>
              </div>
            </div>

            {notificationsError && (
              <div className="notifications-error" role="alert">
                {notificationsError}
              </div>
            )}

            {notificationsLoading ? (
              <div className="notifications-empty">Loading notifications...</div>
            ) : notifications.length === 0 ? (
              <div className="notifications-empty">
                <span className="notifications-empty-icon">♧</span>
                <h2>No notifications yet</h2>
                <p>When someone likes, comments on, or follows you, you'll see it here.</p>
              </div>
            ) : (
              <div className="notifications-list">
                {notifications.map((notification) => {
                  const actor = notification.actor;
                  const notificationType = String(notification.type || "system").toLowerCase();
                  const actorName =
                    actor?.full_name || actor?.username || "Someone";
                  const icon = notificationType === "like"
                    ? "♥"
                    : notificationType === "comment"
                      ? "▤"
                      : notificationType === "follow"
                        ? "＋"
                        : "✦";

                  return (
                    <article
                      className={`notification-item ${notification.is_read ? "is-read" : "is-unread"}`}
                      key={notification.id}
                    >
                      <button
                        type="button"
                        className="notification-open-button"
                        onClick={() => handleOpenNotification(notification)}
                        disabled={notificationActionBusy[notification.id]}
                      >
                        <span className={`notification-type-icon notification-type-${notificationType}`}>
                          {icon}
                        </span>
                        <span className="notification-avatar">
                          {actor?.profile_picture ? (
                            <img src={actor.profile_picture} alt="" />
                          ) : (
                            initials(actor || { full_name: actorName })
                          )}
                        </span>
                        <span className="notification-copy">
                          <strong>{notification.title || `${actorName} interacted with you`}</strong>
                          <span>{notification.message || `${actorName} sent you a notification.`}</span>
                          <small>{formatDate(notification.created_at)}</small>
                        </span>
                        {!notification.is_read && <span className="notification-unread-dot" aria-label="Unread" />}
                      </button>
                      <button
                        type="button"
                        className="notification-delete-button"
                        onClick={() => handleDeleteNotification(notification.id)}
                        disabled={notificationActionBusy[notification.id]}
                        aria-label="Delete notification"
                      >
                        ×
                      </button>
                    </article>
                  );
                })}
              </div>
            )}
          </section>
        </main>
      ) : activePage === "user-profile" ? (
        <main className="profile-page">
          <div className="profile-posts-heading">
            <button
              className="refresh-button"
              type="button"
              onClick={() => setActivePage(profileReturnPage)}
            >
              ← Back
            </button>
          </div>

          {viewedUserLoading ? (
            <div className="home-panel feed-state">Loading profile...</div>
          ) : viewedUserError && !viewedUser ? (
            <div className="home-panel feed-state">
              <h2>Unable to open profile</h2>
              <p>{viewedUserError}</p>
            </div>
          ) : viewedUser ? (
            <>
              <section className="home-panel profile-page-card">
                <div className="home-avatar profile-page-avatar">
                  {viewedUser.profile_picture ? (
                    <img src={viewedUser.profile_picture} alt={`${viewedUser.username || "User"}'s profile`} />
                  ) : (
                    initials(viewedUser)
                  )}
                </div>
                <div className="profile-page-copy">
                  <span className="feed-eyebrow">VIBELY PROFILE</span>
                  <h1>
                    {viewedUser.full_name || viewedUser.username || "Vibely member"}
                    {viewedUser.is_verified && <span className="find-person-verified" title="Verified">✓</span>}
                  </h1>
                  {viewedUser.username && <p className="muted">@{viewedUser.username}</p>}
                  {viewedUser.bio && <p className="profile-page-bio">{viewedUser.bio}</p>}
                  <div className="profile-page-stats">
                    <span><strong>{viewedUserPosts.length}</strong> Posts</span>
                    <button type="button" className="profile-stat-button" onClick={() => { setConnectionsModal("followers"); setConnectionsError(""); }}>
                      <strong>{viewedUserFollowersCount}</strong> Followers
                    </button>
                    <button type="button" className="profile-stat-button" onClick={() => { setConnectionsModal("following"); setConnectionsError(""); }}>
                      <strong>{viewedUserFollowingCount}</strong> Following
                    </button>
                  </div>
                  <button
                    type="button"
                    className={viewedUserIsFollowing ? "follow-button following" : "follow-button"}
                    onClick={handleViewedUserFollow}
                    disabled={viewedUserFollowBusy}
                  >
                    {viewedUserFollowBusy
                      ? "Please wait..."
                      : viewedUserIsFollowing
                        ? "Following"
                        : viewedUserFollowsMe
                          ? "Follow Back"
                          : "Follow"}
                  </button>
                </div>
              </section>

              {viewedUserError && (
                <div className="home-error" role="alert">{viewedUserError}</div>
              )}

              <div className="profile-posts-heading">
                <div>
                  <span className="feed-eyebrow">THEIR MOMENTS</span>
                  <h2>{viewedUser.full_name || viewedUser.username}'s Posts</h2>
                </div>
              </div>

              {viewedUserPosts.length === 0 ? (
                <div className="home-panel feed-state">
                  <h2>No posts yet</h2>
                  <p>This user has not shared any posts.</p>
                </div>
              ) : (
                <div className="profile-post-grid">
                  {viewedUserPosts.map((post) => (
                    <article
                      className={`home-panel profile-post-card${!post.media_url ? " profile-text-only-card" : ""}`}
                      key={post.id}
                      onClick={() => setSelectedProfilePost(post)}
                      onKeyDown={(event) => {
                        if (event.key === "Enter" || event.key === " ") {
                          event.preventDefault();
                          setSelectedProfilePost(post);
                        }
                      }}
                      role="button"
                      tabIndex={0}
                      aria-label="Open post"
                      style={!post.media_url ? {
                        minHeight: "120px",
                        height: "auto",
                        justifyContent: "flex-start",
                        alignContent: "start",
                        padding: "20px",
                      } : undefined}
                    >
                      {post.media_url && post.media_type === "image" && (
                        <img src={post.media_url} alt="User post" loading="lazy" />
                      )}
                      {post.media_url && post.media_type === "video" && (
                        <video src={post.media_url} controls onClick={() => setSelectedProfilePost(post)} />
                      )}
                      
                      {post.caption && <p>{post.caption}</p>}
                      <span>{formatDate(post.created_at)}</span>
                    </article>
                  ))}
                </div>
              )}
            </>
          ) : null}
        </main>
      ) : activePage === "profile" ? (
        <main className="profile-page">
          <section className="home-panel profile-page-card">
            <div className="home-avatar profile-page-avatar">
              {profile?.profile_picture ? (
                <img src={profile.profile_picture} alt="Your profile" />
              ) : (
                initials(profile)
              )}
            </div>
            <div className="profile-page-copy">
              <span className="feed-eyebrow">YOUR VIBELY PROFILE</span>
              <h1>{profile?.full_name || profile?.username || "Vibely member"}</h1>
              {profile?.username && <p className="muted">@{profile.username}</p>}
              {profile?.bio && <p className="profile-page-bio">{profile.bio}</p>}
              <div className="profile-page-stats">
                <span><strong>{myPosts.length}</strong> Posts</span>
                <button type="button" className="profile-stat-button" onClick={() => { setConnectionsModal("followers"); setConnectionsError(""); }}>
                  <strong>{followersCount}</strong> Followers
                </button>
                <button type="button" className="profile-stat-button" onClick={() => { setConnectionsModal("following"); setConnectionsError(""); }}>
                  <strong>{followingCount}</strong> Following
                </button>
              </div>
              <button
                type="button"
                className="profile-edit-trigger profile-page-edit"
                onClick={openProfileEditor}
              >
                Edit Profile
              </button>
            </div>
          </section>

          <section className="home-panel composer-panel profile-composer-panel">
            <div className="composer-heading">
              <div className="home-avatar small-avatar">
                {profile?.profile_picture ? (
                  <img src={profile.profile_picture} alt="" />
                ) : (
                  initials(profile)
                )}
              </div>
              <div>
                <h2>Create a post</h2>
                <p className="muted">Share a moment with your community.</p>
              </div>
            </div>
            <form onSubmit={handleCreatePost} className="create-post-form">
              <textarea
                value={caption}
                onChange={(event) => setCaption(event.target.value)}
                placeholder="What's happening?"
                maxLength={2200}
                rows={3}
              />
              <div className="composer-bottom">
                <input
                  ref={imageInputRef}
                  type="file"
                  accept="image/jpeg,image/png,image/webp,image/gif"
                  onChange={(event) => handleSelectMedia(event, "image")}
                  style={{ display: "none" }}
                  aria-label="Choose a photo"
                />
                <input
                  ref={videoInputRef}
                  type="file"
                  accept="video/mp4,video/webm,video/quicktime"
                  onChange={(event) => handleSelectMedia(event, "video")}
                  style={{ display: "none" }}
                  aria-label="Choose a video"
                />
                <button
                  type="button"
                  onClick={() => imageInputRef.current?.click()}
                  disabled={publishing}
                >
                  + Add Photo
                </button>
                <button
                  type="button"
                  onClick={() => videoInputRef.current?.click()}
                  disabled={publishing}
                >
                  + Add Video
                </button>
                <button type="submit" disabled={publishing}>
                  {uploadingMedia ? "Uploading..." : publishing ? "Posting..." : "Share post"}
                </button>
              </div>
              {selectedFile && previewUrl && (
                <div className="media-preview">
                  {selectedMediaType === "image" ? (
                    <img className="post-media" src={previewUrl} alt="Selected photo preview" />
                  ) : (
                    <video className="post-media" src={previewUrl} controls />
                  )}
                  <div className="media-preview-footer">
                    <p className="composer-note">{selectedFile.name}</p>
                    <button
                      type="button"
                      className="post-action"
                      onClick={handleRemoveMedia}
                      disabled={publishing}
                    >
                      Remove media
                    </button>
                  </div>
                </div>
              )}
              <p className="composer-note">Choose a photo (up to 10 MB) or video (up to 100 MB) from your device.</p>
            </form>
          </section>

          <div className="profile-posts-heading">
            <div>
              <span className="feed-eyebrow">YOUR MOMENTS</span>
              <h2>Your Posts</h2>
            </div>
            <button
              className="refresh-button"
              type="button"
              onClick={loadMyPosts}
              disabled={myPostsLoading}
            >
              {myPostsLoading ? "Loading..." : "Refresh"}
            </button>
          </div>

          {myPostsLoading ? (
            <div className="home-panel feed-state">Loading your posts...</div>
          ) : myPosts.length === 0 ? (
            <div className="home-panel feed-state">
              <h2>No posts yet</h2>
              <p>Create your first post using the composer above.</p>
            </div>
          ) : (
            <div className="profile-post-grid">
              {myPosts.map((post) => (
                <article
                      className={`home-panel profile-post-card${!post.media_url ? " profile-text-only-card" : ""}`}
                      key={post.id}
                      onClick={() => setSelectedProfilePost(post)}
                      onKeyDown={(event) => {
                        if (event.key === "Enter" || event.key === " ") {
                          event.preventDefault();
                          setSelectedProfilePost(post);
                        }
                      }}
                      role="button"
                      tabIndex={0}
                      aria-label="Open post"
                      style={!post.media_url ? {
                        minHeight: "120px",
                        height: "auto",
                        justifyContent: "flex-start",
                        alignContent: "start",
                        padding: "20px",
                      } : undefined}
                    >
                  {post.media_url && post.media_type === "image" && (
                    <img src={post.media_url} alt="Your post" loading="lazy" />
                  )}
                  {post.media_url && post.media_type === "video" && (
                    <video src={post.media_url} controls onClick={() => setSelectedProfilePost(post)} />
                  )}
                  
                  {post.caption && <p>{post.caption}</p>}
                  <span>{formatDate(post.created_at)}</span>
                </article>
              ))}
            </div>
          )}
        </main>
      ) : (
        <main className="home-feed-page" id="top">
          <section className="home-main">
          <div className="feed-heading feed-heading-actions-only">
            <button className="refresh-button" type="button" onClick={loadFeed} disabled={loading}>
              {loading ? "Loading..." : "Refresh"}
            </button>
          </div>

          {loading ? (
            <div className="home-panel feed-state">Loading your feed...</div>
          ) : posts.length === 0 ? (
            <div className="home-panel feed-state">
              <h2>Your feed is waiting</h2>
              <p>Share your first post or follow people to build your Vibely community.</p>
            </div>
          ) : (
            <div className="feed-list">
              {posts.map((post) => (
                <article className="home-panel post-card" id={`post-${post.id}`} key={post.id}>
                  <div className="post-author-row">
                    <div className="home-avatar small-avatar">
                      {post.author?.profile_picture ? (
                        <img src={post.author.profile_picture} alt="" />
                      ) : (
                        initials(post.author)
                      )}
                    </div>
                    <div className="post-author-copy">
                      <strong>{post.author?.full_name || post.author?.username || "Vibely user"}</strong>
                      <span>
                        {post.author?.username ? `@${post.author.username} · ` : ""}
                        {formatDate(post.created_at)}
                      </span>
                    </div>
                    {profile?.id === post.user_id && (
                      <button
                        type="button"
                        className="post-delete"
                        onClick={() => handleDeletePost(post.id)}
                        aria-label="Delete post"
                      >
                        Delete
                      </button>
                    )}
                  </div>

                  {post.caption && <p className="post-caption">{post.caption}</p>}

                  {post.media_url && post.media_type === "image" && (
                    <img className="post-media" src={post.media_url} alt="Post media" loading="lazy" />
                  )}
                  {post.media_url && post.media_type === "video" && (
                    <video className="post-media" src={post.media_url} controls />
                  )}
                  {post.media_url && !["image", "video"].includes(post.media_type) && (
                    <a className="post-media-link" href={post.media_url} target="_blank" rel="noreferrer">
                      Open attached media
                    </a>
                  )}

                  <div className="post-actions">
                    <button
                      type="button"
                      className={post.likedByMe ? "post-action liked" : "post-action"}
                      onClick={() => handleToggleLike(post)}
                      disabled={likeBusy[post.id]}
                    >
                      {post.likedByMe ? "♥ Liked" : "♡ Like"} ·{" "}
                      <span
                        role="button"
                        tabIndex={0}
                        title="See who liked this post"
                        onClick={(event) => {
                          event.stopPropagation();
                          handleShowLikes(post.id);
                        }}
                        onKeyDown={(event) => {
                          if (event.key === "Enter" || event.key === " ") {
                            event.preventDefault();
                            event.stopPropagation();
                            handleShowLikes(post.id);
                          }
                        }}
                        style={{ textDecoration: "underline", cursor: "pointer" }}
                      >
                        {Number(post.likeCount ?? post.like_count ?? post.likes_count ?? 0)}
                      </span>
                    </button>
                    <button
                      type="button"
                      className="post-action"
                      onClick={() => handleToggleComments(post.id)}
                    >
                      ◯ {expandedComments[post.id]
                        ? "Hide comments"
                        : `Comments · ${Number(commentCounts[post.id] ?? post.commentCount ?? post.comment_count ?? post.comments_count ?? commentsByPost[post.id]?.length ?? 0)}`}
                    </button>
                    <button
                      type="button"
                      className="post-action"
                      onClick={() => handleSharePost(post)}
                    >
                      ↗ Share
                    </button>
                  </div>

                  {showLikesForPost === post.id && (
                    <div className="comments-area">
                      <div className="profile-modal-heading">
                        <h3>Liked by</h3>
                        <button
                          type="button"
                          className="profile-modal-close"
                          onClick={() => setShowLikesForPost(null)}
                          aria-label="Close likes"
                        >
                          ×
                        </button>
                      </div>
                      {likesLoading[post.id] ? (
                        <p className="muted">Loading likes...</p>
                      ) : (likesByPost[post.id] || []).length === 0 ? (
                        <p className="muted">No likes yet.</p>
                      ) : (
                        <div className="connections-list">
                          {(likesByPost[post.id] || []).map((entry, index) => {
                            const person = entry?.user || entry?.liker || entry?.author || entry;
                            return (
                              <div className="connection-user-row" key={person?.id || entry?.id || index}>
                                <span className="home-avatar small-avatar">
                                  {person?.profile_picture
                                    ? <img src={person.profile_picture} alt="" />
                                    : initials(person)}
                                </span>
                                <span className="connection-user-copy">
                                  <strong>{person?.full_name || person?.username || "Vibely user"}</strong>
                                  {person?.username && <small>@{person.username}</small>}
                                </span>
                              </div>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  )}

                  {expandedComments[post.id] && (
                    <div className="comments-area">
                      {commentLoading[post.id] ? (
                        <p className="muted">Loading comments...</p>
                      ) : (commentsByPost[post.id] || []).length === 0 ? (
                        <p className="muted">No comments yet. Start the conversation.</p>
                      ) : (
                        <div className="comments-list">
                          {(commentsByPost[post.id] || []).map((comment) => (
                            <div className="comment-row" key={comment.id}>
                              <strong>@{comment.author?.username || "user"}</strong>
                              <span>{comment.content}</span>
                              {(comment.user_id === profile?.id ||
                                comment.author?.id === profile?.id) && (
                                <button
                                  type="button"
                                  className="post-delete"
                                  onClick={() => handleDeleteComment(post.id, comment)}
                                  disabled={commentDeleting[comment.id]}
                                  aria-label="Delete your comment"
                                >
                                  {commentDeleting[comment.id] ? "Deleting..." : "Delete"}
                                </button>
                              )}
                            </div>
                          ))}
                        </div>
                      )}
                      <form className="comment-form" onSubmit={(event) => handleAddComment(event, post.id)}>
                        <input
                          value={commentDrafts[post.id] || ""}
                          onChange={(event) =>
                            setCommentDrafts((current) => ({
                              ...current,
                              [post.id]: event.target.value,
                            }))
                          }
                          placeholder="Write a comment..."
                          maxLength={1000}
                          aria-label="Write a comment"
                        />
                        <button type="submit" disabled={commentSending[post.id] || !(commentDrafts[post.id] || "").trim()}>
                          {commentSending[post.id] ? "Sending..." : "Send"}
                        </button>
                      </form>
                    </div>
                  )}
                </article>
              ))}
            </div>
          )}
          </section>
        </main>
      )}

      <nav className="bottom-navigation" aria-label="Main navigation">
        <button
          type="button"
          className={activePage === "home" ? "bottom-navigation-item active" : "bottom-navigation-item"}
          onClick={() => setActivePage("home")}
          aria-current={activePage === "home" ? "page" : undefined}
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="m3 10 9-7 9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1z" />
          </svg>
          <span>Home</span>
        </button>
        <button
          type="button"
          className={activePage === "people" ? "bottom-navigation-item active" : "bottom-navigation-item"}
          onClick={() => setActivePage("people")}
          aria-current={activePage === "people" ? "page" : undefined}
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <circle cx="10" cy="8" r="3.5" />
            <path d="M3.5 20c.5-3.5 2.7-5.5 6.5-5.5s6 2 6.5 5.5" />
            <path d="M16 5.2a3.5 3.5 0 0 1 0 6.6M18 14.7c1.6.8 2.4 2.5 2.6 4.3" />
          </svg>
          <span>Find People</span>
        </button>
        <button
          type="button"
          className={activePage === "messages" ? "bottom-navigation-item active" : "bottom-navigation-item"}
          onClick={() => setActivePage("messages")}
          aria-current={activePage === "messages" ? "page" : undefined}
          style={{ position: "relative" }}
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M4 5.5A2.5 2.5 0 0 1 6.5 3h11A2.5 2.5 0 0 1 20 5.5v8a2.5 2.5 0 0 1-2.5 2.5H10l-5.5 4v-4.5A2.5 2.5 0 0 1 2 13V5.5z" />
            <path d="M7.5 8h9M7.5 11.5h6" />
          </svg>
          <span className="bottom-navigation-label">
            Messages
          </span>
          {unreadMessagesCount > 0 && (
            <span
              className="bottom-navigation-count"
              aria-label={`${unreadMessagesCount} unread messages`}
              style={{
                position: "absolute",
                top: 5,
                right: 18,
                minWidth: 17,
                height: 17,
                padding: "0 4px",
                borderRadius: 999,
                display: "grid",
                placeItems: "center",
                background: "#e638a8",
                color: "#fff",
                fontSize: 10,
                fontWeight: 700,
                lineHeight: 1,
              }}
            >
              {unreadMessagesCount > 99 ? "99+" : unreadMessagesCount}
            </span>
          )}
        </button>
        <button
          type="button"
          className={activePage === "profile" ? "bottom-navigation-item active" : "bottom-navigation-item"}
          onClick={() => setActivePage("profile")}
          aria-current={activePage === "profile" ? "page" : undefined}
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <circle cx="12" cy="8" r="3.5" />
            <path d="M4.5 21c.5-4.2 3-6.5 7.5-6.5s7 2.3 7.5 6.5" />
          </svg>
          <span>Profile</span>
        </button>
      </nav>

      {connectionsModal && (
        <div
          className="profile-modal-backdrop"
          role="presentation"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setConnectionsModal(null);
          }}
        >
          <section className="profile-modal" role="dialog" aria-modal="true" aria-labelledby="connections-modal-title">
            <div className="profile-modal-heading">
              <div>
                <h2 id="connections-modal-title">
                  {connectionsModal === "followers" ? "Followers" : "Following"}
                </h2>
                <p className="muted">
                  {activePage === "user-profile"
                    ? (viewedUser?.full_name || viewedUser?.username || "User")
                    : (profile?.full_name || profile?.username || "Your profile")}
                </p>
              </div>
              <button type="button" className="profile-modal-close" onClick={() => setConnectionsModal(null)} aria-label="Close">
                ×
              </button>
            </div>
            {(() => {
              const entries = activePage === "user-profile"
                ? (connectionsModal === "followers" ? viewedUserFollowers : viewedUserFollowing)
                : (connectionsModal === "followers" ? myFollowers : myFollowing);
              const people = entries.map((entry) =>
                connectionsModal === "followers"
                  ? (entry?.follower || entry?.user || entry)
                  : (entry?.following || entry?.followed || entry?.user || entry)
              ).filter((person) => person && (person.id || person.username));

              if (!people.length) {
                return <p className="muted" style={{ padding: "18px 4px" }}>No {connectionsModal} yet.</p>;
              }

              return (
                <div className="connections-list">
                  {people.map((person, index) => (
                    <button
                      type="button"
                      className="connection-user-row"
                      key={person.id || person.username || index}
                      onClick={() => {
                        setConnectionsModal(null);
                        if (person.id && person.id !== profile?.id) {
                          openUserProfile(person.id, activePage);
                        } else if (person.id === profile?.id) {
                          setActivePage("profile");
                        }
                      }}
                    >
                      <span className="home-avatar small-avatar">
                        {person.profile_picture
                          ? <img src={person.profile_picture} alt="" />
                          : initials(person)}
                      </span>
                      <span className="connection-user-copy">
                        <strong>{person.full_name || person.username || "Vibely user"}</strong>
                        {person.username && <small>@{person.username}</small>}
                      </span>
                    </button>
                  ))}
                </div>
              );
            })()}
          </section>
        </div>
      )}

      {selectedProfilePost && (
        <div
          role="presentation"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) {
              setSelectedProfilePost(null);
            }
          }}
          style={{
            position: "fixed",
            inset: 0,
            zIndex: 1000,
            background: "#08040dcc",
            backdropFilter: "blur(10px)",
            overflowY: "auto",
            padding: "24px 16px 40px",
          }}
        >
          <button
            type="button"
            onClick={() => setSelectedProfilePost(null)}
            aria-label="Close posts"
            style={{
              position: "fixed",
              top: 18,
              right: 22,
              zIndex: 1002,
              width: 42,
              height: 42,
              borderRadius: 12,
              border: "1px solid #694077",
              background: "#160d20",
              color: "#f1c5f1",
              fontSize: 24,
              cursor: "pointer",
            }}
          >
            ×
          </button>
          <div
            style={{
              width: "min(100%, 760px)",
              margin: "0 auto",
              display: "flex",
              flexDirection: "column",
              gap: 22,
            }}
          >
            {(activePage === "profile" ? myPosts : viewedUserPosts).map((post) => (
              <article
                key={post.id}
                id={`profile-view-post-${post.id}`}
                className="home-panel"
                style={{
                  padding: 18,
                  scrollMarginTop: 20,
                  border: post.id === selectedProfilePost.id
                    ? "1px solid #b65bd2"
                    : undefined,
                }}
              >
                <div style={{ marginBottom: 12 }}>
                  <strong>
                    {activePage === "profile"
                      ? (profile?.full_name || profile?.username || "You")
                      : (viewedUser?.full_name || viewedUser?.username || "Vibely user")}
                  </strong>
                  <p className="muted" style={{ margin: "5px 0 0" }}>
                    {formatDate(post.created_at)}
                  </p>
                </div>
                {post.media_url && post.media_type === "image" && (
                  <img
                    src={post.media_url}
                    alt="Post"
                    loading="lazy"
                    style={{
                      display: "block",
                      width: "100%",
                      maxHeight: "78vh",
                      objectFit: "contain",
                      borderRadius: 12,
                    }}
                  />
                )}
                {post.media_url && post.media_type === "video" && (
                  <video
                    src={post.media_url}
                    controls
                    style={{
                      display: "block",
                      width: "100%",
                      maxHeight: "78vh",
                      borderRadius: 12,
                    }}
                  />
                )}
                {!post.media_url && post.caption && (
                  <p className="post-caption">{post.caption}</p>
                )}
                {post.caption && post.media_url && (
                  <p style={{ margin: "12px 0 0" }}>{post.caption}</p>
                )}

                <div className="post-actions" style={{ marginTop: 16 }}>
                  <button
                    type="button"
                    className={post.likedByMe ? "post-action liked" : "post-action"}
                    onClick={() => handleToggleLike(post)}
                    disabled={likeBusy[post.id]}
                  >
                    {post.likedByMe ? "♥ Liked" : "♡ Like"} ·{" "}
                    <span
                      role="button"
                      tabIndex={0}
                      title="See who liked this post"
                      onClick={(event) => {
                        event.stopPropagation();
                        handleShowLikes(post.id);
                      }}
                      onKeyDown={(event) => {
                        if (event.key === "Enter" || event.key === " ") {
                          event.preventDefault();
                          event.stopPropagation();
                          handleShowLikes(post.id);
                        }
                      }}
                      style={{ textDecoration: "underline", cursor: "pointer" }}
                    >
                      {Number(post.likeCount ?? post.like_count ?? post.likes_count ?? 0)}
                    </span>
                  </button>
                  <button
                    type="button"
                    className="post-action"
                    onClick={() => handleToggleComments(post.id)}
                  >
                    ◯ {expandedComments[post.id] ? "Hide comments" : `Comments · ${Number(commentCounts[post.id] ?? post.commentCount ?? post.comment_count ?? post.comments_count ?? commentsByPost[post.id]?.length ?? 0)}`}
                  </button>
                  <button
                    type="button"
                    className="post-action"
                    onClick={() => handleSharePost(post)}
                  >
                    ↗ Share
                  </button>
                  {profile?.id === post.user_id && (
                    <button
                      type="button"
                      className="post-action"
                      onClick={() => handleDeletePost(post.id)}
                    >
                      Delete
                    </button>
                  )}
                </div>

                {showLikesForPost === post.id && (
                  <div className="comments-area">
                    <div className="profile-modal-heading">
                      <h3>Liked by</h3>
                      <button
                        type="button"
                        className="profile-modal-close"
                        onClick={() => setShowLikesForPost(null)}
                        aria-label="Close likes"
                      >
                        ×
                      </button>
                    </div>
                    {likesLoading[post.id] ? (
                      <p className="muted">Loading likes...</p>
                    ) : (likesByPost[post.id] || []).length === 0 ? (
                      <p className="muted">No likes yet.</p>
                    ) : (
                      <div className="connections-list">
                        {(likesByPost[post.id] || []).map((entry, index) => {
                          const person = entry?.user || entry?.liker || entry?.author || entry;
                          return (
                            <div className="connection-user-row" key={person?.id || entry?.id || index}>
                              <span className="home-avatar small-avatar">
                                {person?.profile_picture
                                  ? <img src={person.profile_picture} alt="" />
                                  : initials(person)}
                              </span>
                              <span className="connection-user-copy">
                                <strong>{person?.full_name || person?.username || "Vibely user"}</strong>
                                {person?.username && <small>@{person.username}</small>}
                              </span>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                )}

                {expandedComments[post.id] && (
                  <div className="comments-area">
                    {commentLoading[post.id] ? (
                      <p className="muted">Loading comments...</p>
                    ) : (commentsByPost[post.id] || []).length === 0 ? (
                      <p className="muted">No comments yet. Start the conversation.</p>
                    ) : (
                      <div className="comments-list">
                        {(commentsByPost[post.id] || []).map((comment) => (
                          <div className="comment-row" key={comment.id}>
                            <strong>@{comment.author?.username || "user"}</strong>
                            <span>{comment.content}</span>
                            {(comment.user_id === profile?.id || comment.author?.id === profile?.id) && (
                              <button
                                type="button"
                                className="post-delete"
                                onClick={() => handleDeleteComment(post.id, comment)}
                                disabled={commentDeleting[comment.id]}
                              >
                                {commentDeleting[comment.id] ? "Deleting..." : "Delete"}
                              </button>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                    <form className="comment-form" onSubmit={(event) => handleAddComment(event, post.id)}>
                      <input
                        type="text"
                        value={commentDrafts[post.id] || ""}
                        onChange={(event) => setCommentDrafts((current) => ({
                          ...current,
                          [post.id]: event.target.value,
                        }))}
                        placeholder="Write a comment..."
                        aria-label="Write a comment"
                      />
                      <button type="submit" disabled={commentSending[post.id]}>
                        {commentSending[post.id] ? "Posting..." : "Post"}
                      </button>
                    </form>
                  </div>
                )}
              </article>
            ))}
          </div>
        </div>
      )}

      {showProfileEditor && (
        <div
          className="profile-modal-backdrop"
          role="presentation"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget && !profileSaving) {
              closeProfileEditor();
            }
          }}
        >
          <section
            className="profile-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="profile-modal-title"
          >
            <div className="profile-modal-heading">
              <div>
                <h2 id="profile-modal-title">Edit Profile</h2>
                <p>Keep your Vibely profile up to date.</p>
              </div>
              <button
                type="button"
                className="profile-modal-close"
                onClick={closeProfileEditor}
                disabled={profileSaving}
                aria-label="Close edit profile"
              >
                ×
              </button>
            </div>

            <form className="profile-edit-form" onSubmit={handleSaveProfile}>
              <div className="profile-photo-editor">
                <div className="home-avatar profile-edit-avatar">
                  {profileImagePreview ? (
                    <img src={profileImagePreview} alt="Profile preview" />
                  ) : (
                    initials(profileForm)
                  )}
                </div>
                <div className="profile-photo-actions">
                  <strong>Profile photo</strong>
                  <span>JPG, PNG, WEBP or GIF · Up to 10 MB</span>
                  <input
                    ref={profileImageInputRef}
                    type="file"
                    accept="image/jpeg,image/png,image/webp,image/gif"
                    onChange={handleProfileImageSelect}
                    hidden
                  />
                  <button
                    type="button"
                    className="profile-photo-button"
                    onClick={() => profileImageInputRef.current?.click()}
                    disabled={profileSaving}
                  >
                    Choose Photo
                  </button>
                </div>
              </div>

              <label className="profile-edit-field">
                <span>Full Name</span>
                <input
                  type="text"
                  value={profileForm.full_name}
                  onChange={(event) =>
                    setProfileForm((current) => ({
                      ...current,
                      full_name: event.target.value,
                    }))
                  }
                  maxLength={100}
                  placeholder="Your full name"
                />
              </label>

              <label className="profile-edit-field">
                <span>Username</span>
                <input
                  type="text"
                  value={profileForm.username}
                  onChange={(event) =>
                    setProfileForm((current) => ({
                      ...current,
                      username: event.target.value,
                    }))
                  }
                  minLength={3}
                  maxLength={30}
                  required
                  placeholder="Your username"
                />
              </label>

              <label className="profile-edit-field">
                <span>Bio</span>
                <textarea
                  value={profileForm.bio}
                  onChange={(event) =>
                    setProfileForm((current) => ({
                      ...current,
                      bio: event.target.value,
                    }))
                  }
                  maxLength={500}
                  rows={3}
                  placeholder="Tell people a little about yourself"
                />
                <small>{profileForm.bio.length}/500</small>
              </label>

              {profileSaveError && (
                <p className="profile-edit-error" role="alert">
                  {profileSaveError}
                </p>
              )}

              <div className="profile-edit-actions">
                <button
                  type="button"
                  className="profile-cancel-button"
                  onClick={closeProfileEditor}
                  disabled={profileSaving}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="profile-save-button"
                  disabled={profileSaving}
                >
                  {profileSaving ? "Saving..." : "Save Changes"}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
    </main>
  );
}
      