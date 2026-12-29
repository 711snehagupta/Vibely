import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  usersAPI,
  conversationsAPI,
  conversationMembersAPI,
  messagesAPI,
  apiRequest,
} from "./api";
import "./messages.css";

function userLabel(user) {
  return user?.full_name || user?.username || "Vibely user";
}

function userInitial(user) {
  return userLabel(user).trim().slice(0, 1).toUpperCase() || "V";
}

function shortTime(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}

function conversationLabel(conversation, members, currentUserId) {
  if (conversation?.name) return conversation.name;
  const otherMembers = (members || []).filter((user) => user?.id !== currentUserId);
  if (conversation?.type === "group") {
    return otherMembers.map(userLabel).join(", ") || "Group conversation";
  }
  return otherMembers[0] ? userLabel(otherMembers[0]) : "Direct conversation";
}

// Message APIs can expose the sender ID as sender_id, user_id, or a nested sender/user.
// Normalize these shapes so the current user's messages are always aligned on the right.
function isOwnMessage(message, profile) {
  const currentUserId = profile?.id ?? profile?.user_id;
  if (currentUserId == null) return false;

  const senderIds = [
    message?.sender_id,
    message?.user_id,
    message?.author_id,
    message?.sender?.id,
    message?.user?.id,
    message?.author?.id,
  ].filter((value) => value != null);

  if (senderIds.some((senderId) => String(senderId) === String(currentUserId))) {
    return true;
  }

  // Username fallback covers response schemas that return sender details but omit sender_id.
  const currentUsername = profile?.username?.trim().toLowerCase();
  const senderUsername = (
    message?.sender?.username ||
    message?.user?.username ||
    message?.author?.username
  )?.trim().toLowerCase();

  return Boolean(currentUsername && senderUsername && currentUsername === senderUsername);
}

export default function Messages({ profile, onOpenPeople, onUnreadCountChange, theme = "dark" }) {
  const [conversations, setConversations] = useState([]);
  const [conversationsLoading, setConversationsLoading] = useState(true);
  const [conversationsLoaded, setConversationsLoaded] = useState(false);
  const [selectedConversationId, setSelectedConversationId] = useState(null);
  const [selectedMembers, setSelectedMembers] = useState([]);
  const [messages, setMessages] = useState([]);
  const [messagesLoading, setMessagesLoading] = useState(false);
  const [messageDraft, setMessageDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [pageError, setPageError] = useState("");
  const [newMode, setNewMode] = useState(null);
  const [userQuery, setUserQuery] = useState("");
  const [userResults, setUserResults] = useState([]);
  const [userSearchLoading, setUserSearchLoading] = useState(false);
  const [startingUserId, setStartingUserId] = useState(null);
  const [groupName, setGroupName] = useState("");
  const [selectedGroupUsers, setSelectedGroupUsers] = useState([]);
  const [editingMessageId, setEditingMessageId] = useState(null);
  const [editingDraft, setEditingDraft] = useState("");
  const [messageActionBusy, setMessageActionBusy] = useState({});
  const [attachment, setAttachment] = useState(null);
  const [attachmentPreview, setAttachmentPreview] = useState("");
  const [addingMember, setAddingMember] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const attachmentInputRef = useRef(null);
  const messagesThreadRef = useRef(null);
  const shouldAutoScrollRef = useRef(true);

  const selectedConversation = useMemo(
    () => conversations.find((item) => item.id === selectedConversationId) || null,
    [conversations, selectedConversationId]
  );

  const loadConversations = useCallback(async () => {
    setConversationsLoading(true);
    setPageError("");
    try {
      const result = await conversationsAPI.getMyConversations(1, 50);
      const list = result?.conversations || [];
      const enriched = await Promise.all(
        list.map(async (conversation) => {
          const [memberResult, latestResult] = await Promise.allSettled([
            conversationMembersAPI.getConversationMembers(conversation.id, 1, 50),
            messagesAPI.getLatestMessage(conversation.id),
          ]);
          const users = memberResult.status === "fulfilled"
            ? (memberResult.value?.members || [])
                .map((member) => member.user || member)
                .filter((user) => user?.id)
            : [];
          const latest = latestResult.status === "fulfilled" ? latestResult.value : null;
          return {
            ...conversation,
            members: users,
            latestMessage: latest,
            displayTitle: conversationLabel(conversation, users, profile?.id),
          };
        })
      );
      setConversations(enriched);
      setConversationsLoaded(true);
      if (selectedConversationId && !enriched.some((item) => item.id === selectedConversationId)) {
        setSelectedConversationId(null);
        setMessages([]);
        setSelectedMembers([]);
      }
    } catch (error) {
      setPageError(error.message || "Unable to load conversations.");
    } finally {
      setConversationsLoading(false);
    }
  }, [profile?.id, selectedConversationId]);

  const loadMessages = useCallback(async (conversationId, showLoader = true) => {
    if (!conversationId) return;
    if (showLoader) setMessagesLoading(true);
    try {
      const [messageResult, memberResult] = await Promise.all([
        messagesAPI.getConversationMessages(conversationId, 1, 100),
        conversationMembersAPI.getConversationMembers(conversationId, 1, 50),
      ]);
      const ordered = [...(messageResult?.messages || [])].sort(
        (a, b) => new Date(a.created_at).getTime() - new Date(b.created_at).getTime()
      );
      setMessages(ordered);
      setSelectedMembers(
        (memberResult?.members || [])
          .map((member) => member.user || member)
          .filter((user) => user?.id)
      );
    } catch (error) {
      if (showLoader) setPageError(error.message || "Unable to load messages.");
    } finally {
      if (showLoader) setMessagesLoading(false);
    }
  }, []);

  useEffect(() => {
    loadConversations();
  }, [loadConversations]);

  // Keep the global Messages badge in sync with unread messages addressed to this user.
  useEffect(() => {
    if (!conversationsLoaded || typeof onUnreadCountChange !== "function") return;
    const totalUnread = conversations.reduce(
      (sum, conversation) =>
        sum + Math.max(0, Number(conversation.unread_count) || 0),
      0
    );
    onUnreadCountChange(totalUnread);
  }, [conversations, conversationsLoaded, onUnreadCountChange]);

  useEffect(() => {
    if (!selectedConversationId) return undefined;
    // Start each newly opened conversation at its latest message and mark it read.
    shouldAutoScrollRef.current = true;
    loadMessages(selectedConversationId, true);

    let cancelled = false;
    const markSelectedConversationRead = async () => {
      try {
        await apiRequest(
          `/api/v1/conversations/${encodeURIComponent(selectedConversationId)}/read`,
          { method: "POST" }
        );
        if (cancelled) return;
        setConversations((current) =>
          current.map((conversation) =>
            conversation.id === selectedConversationId
              ? { ...conversation, unread_count: 0 }
              : conversation
          )
        );
      } catch {
        // Keep the current count if marking this conversation as read fails.
      }
    };

    markSelectedConversationRead();
    const refreshId = window.setInterval(() => {
      loadMessages(selectedConversationId, false);
      markSelectedConversationRead();
    }, 5000);
    return () => {
      cancelled = true;
      window.clearInterval(refreshId);
    };
  }, [selectedConversationId, loadMessages]);

  useEffect(() => {
    const thread = messagesThreadRef.current;
    if (!thread || !shouldAutoScrollRef.current) return;

    // Scroll only inside the message thread, keeping newest messages at the bottom.
    window.requestAnimationFrame(() => {
      thread.scrollTo({ top: thread.scrollHeight, behavior: "smooth" });
    });
  }, [messages]);

  const handleThreadScroll = () => {
    const thread = messagesThreadRef.current;
    if (!thread) return;
    const distanceFromBottom =
      thread.scrollHeight - thread.scrollTop - thread.clientHeight;
    shouldAutoScrollRef.current = distanceFromBottom < 120;
  };

  useEffect(() => {
    return () => {
      if (attachmentPreview.startsWith("blob:")) {
        URL.revokeObjectURL(attachmentPreview);
      }
    };
  }, [attachmentPreview]);

  const startUserSearch = async (event) => {
    event?.preventDefault();
    const query = userQuery.trim();
    if (!query) {
      setUserResults([]);
      return;
    }
    setUserSearchLoading(true);
    setPageError("");
    try {
      const result = await usersAPI.searchUsers(query, 1, 20);
      setUserResults((result?.users || []).filter((user) => user.id !== profile?.id));
    } catch (error) {
      setPageError(error.message || "Unable to search users.");
    } finally {
      setUserSearchLoading(false);
    }
  };

  const handleStartDirect = async (user) => {
    if (startingUserId) return;
    setStartingUserId(user.id);
    setPageError("");
    try {
      const created = await conversationsAPI.createConversation({
        type: "direct",
        member_user_ids: [user.id],
        name: null,
      });
      await loadConversations();
      setSelectedConversationId(created.id);
      setNewMode(null);
      setUserQuery("");
      setUserResults([]);
    } catch (error) {
      setPageError(error.message || "Unable to start this conversation.");
    } finally {
      setStartingUserId(null);
    }
  };

  const toggleGroupUser = (user) => {
    setSelectedGroupUsers((current) =>
      current.some((item) => item.id === user.id)
        ? current.filter((item) => item.id !== user.id)
        : [...current, user]
    );
  };

  const handleCreateGroup = async () => {
    if (!selectedGroupUsers.length) {
      setPageError("Select at least one person for the group.");
      return;
    }
    setStartingUserId("group");
    setPageError("");
    try {
      const created = await conversationsAPI.createConversation({
        type: "group",
        member_user_ids: selectedGroupUsers.map((user) => user.id),
        name: groupName.trim() || null,
      });
      await loadConversations();
      setSelectedConversationId(created.id);
      setNewMode(null);
      setGroupName("");
      setUserQuery("");
      setUserResults([]);
      setSelectedGroupUsers([]);
    } catch (error) {
      setPageError(error.message || "Unable to create the group.");
    } finally {
      setStartingUserId(null);
    }
  };

  const handleSendMessage = async (event) => {
    event.preventDefault();
    if (!selectedConversationId || sending) return;
    const cleanContent = messageDraft.trim();
    if (!cleanContent && !attachment) return;
    setSending(true);
    setPageError("");
    try {
      let uploaded = null;
      if (attachment) {
        const formData = new FormData();
        formData.append("file", attachment);
        uploaded = await apiRequest("/api/v1/media/upload", {
          method: "POST",
          body: formData,
        });
      }
      const sent = await messagesAPI.sendMessage(selectedConversationId, {
        content: cleanContent || null,
        message_type: uploaded?.media_type || "text",
        media_url: uploaded?.media_url || null,
      });
      shouldAutoScrollRef.current = true;
      setMessages((current) => [...current, sent]);
      setMessageDraft("");
      clearAttachment();
      loadConversations();
    } catch (error) {
      setPageError(error.message || "Unable to send this message.");
    } finally {
      setSending(false);
    }
  };

  const clearAttachment = () => {
    if (attachmentPreview.startsWith("blob:")) URL.revokeObjectURL(attachmentPreview);
    setAttachment(null);
    setAttachmentPreview("");
    if (attachmentInputRef.current) attachmentInputRef.current.value = "";
  };

  const handleAttachmentSelect = (event) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    const isImage = file.type.startsWith("image/") && [
      "image/jpeg", "image/png", "image/webp", "image/gif",
    ].includes(file.type);
    const isVideo = ["video/mp4", "video/webm", "video/quicktime"].includes(file.type);
    if (!isImage && !isVideo) {
      setPageError("Choose a JPG, PNG, WEBP, GIF, MP4, WEBM or MOV file.");
      return;
    }
    const maxSize = isImage ? 10 * 1024 * 1024 : 100 * 1024 * 1024;
    if (file.size > maxSize) {
      setPageError(isImage ? "Image size must be 10 MB or less." : "Video size must be 100 MB or less.");
      return;
    }
    clearAttachment();
    setAttachment(file);
    setAttachmentPreview(URL.createObjectURL(file));
    setPageError("");
  };

  const handleSaveEdit = async (message) => {
    const content = editingDraft.trim();
    if (!content) {
      setPageError("Message cannot be empty.");
      return;
    }
    setMessageActionBusy((current) => ({ ...current, [message.id]: true }));
    try {
      const updated = await messagesAPI.updateMessage(selectedConversationId, message.id, { content });
      setMessages((current) => current.map((item) => item.id === message.id ? updated : item));
      setEditingMessageId(null);
      setEditingDraft("");
    } catch (error) {
      setPageError(error.message || "Unable to edit this message.");
    } finally {
      setMessageActionBusy((current) => ({ ...current, [message.id]: false }));
    }
  };

  const handleDeleteMessage = async (message) => {
    if (!window.confirm("Delete this message?")) return;
    setMessageActionBusy((current) => ({ ...current, [message.id]: true }));
    try {
      await messagesAPI.deleteMessage(selectedConversationId, message.id);
      setMessages((current) => current.filter((item) => item.id !== message.id));
    } catch (error) {
      setPageError(error.message || "Unable to delete this message.");
    } finally {
      setMessageActionBusy((current) => ({ ...current, [message.id]: false }));
    }
  };

  const handleAddMember = async (user) => {
    if (!selectedConversationId || selectedConversation?.type !== "group") return;
    try {
      await conversationMembersAPI.addConversationMember(selectedConversationId, user.id);
      await loadMessages(selectedConversationId, false);
      setUserResults((current) => current.filter((item) => item.id !== user.id));
      setPageError("");
    } catch (error) {
      setPageError(error.message || "Unable to add this group member.");
    }
  };

  const handleLeaveConversation = async () => {
    if (!selectedConversationId || !window.confirm("Leave this group conversation?")) return;
    setLeaving(true);
    try {
      await conversationMembersAPI.leaveConversationAsMember(selectedConversationId);
      setSelectedConversationId(null);
      setMessages([]);
      await loadConversations();
    } catch (error) {
      setPageError(error.message || "Unable to leave this conversation.");
    } finally {
      setLeaving(false);
    }
  };

  const activeTitle = selectedConversation
    ? conversationLabel(selectedConversation, selectedMembers.length ? selectedMembers : selectedConversation.members, profile?.id)
    : "Select a conversation";

  return (
    <main className={`messages-page${theme === "light" ? " messages-theme-light" : ""}`}>
      <div className="messages-page-heading">
        <div>
          <span className="feed-eyebrow">STAY CONNECTED</span>
          <h1>Messages</h1>
          <p className="messages-subtitle">Private conversations with your Vibely community.</p>
        </div>
        <div className="messages-heading-actions">
          <button type="button" className="messages-outline-button" onClick={() => { setNewMode(newMode === "direct" ? null : "direct"); setUserResults([]); setUserQuery(""); }}>
            + New chat
          </button>
          <button type="button" className="messages-primary-button" onClick={() => { setNewMode(newMode === "group" ? null : "group"); setUserResults([]); setUserQuery(""); }}>
            + New group
          </button>
        </div>
      </div>

      {pageError && (
        <div className="messages-error" role="alert">
          {pageError}
          <button type="button" onClick={() => setPageError("")} aria-label="Dismiss error">×</button>
        </div>
      )}

      <section className="messages-workspace">
        <aside className="messages-sidebar">
          {newMode && (
            <div className="messages-new-panel">
              <div className="messages-new-heading">
                <strong>{newMode === "group" ? "Create a group" : "Start a conversation"}</strong>
                <button type="button" onClick={() => { setNewMode(null); setUserResults([]); setUserQuery(""); setSelectedGroupUsers([]); }} aria-label="Close new chat">×</button>
              </div>
              {newMode === "group" && (
                <input className="messages-input" value={groupName} onChange={(event) => setGroupName(event.target.value)} placeholder="Group name (optional)" maxLength={100} />
              )}
              <form className="messages-search-form" onSubmit={startUserSearch}>
                <input className="messages-input" value={userQuery} onChange={(event) => setUserQuery(event.target.value)} placeholder="Search name or username" />
                <button type="submit" className="messages-primary-button" disabled={userSearchLoading}>{userSearchLoading ? "..." : "Search"}</button>
              </form>
              {newMode === "group" && selectedGroupUsers.length > 0 && (
                <div className="messages-selected-users">
                  {selectedGroupUsers.map((user) => (
                    <button type="button" key={user.id} onClick={() => toggleGroupUser(user)}>{userLabel(user)} ×</button>
                  ))}
                </div>
              )}
              {userSearchLoading ? <p className="messages-muted">Searching people...</p> : userResults.length > 0 ? (
                <div className="messages-user-results">
                  {userResults.map((user) => {
                    const selected = selectedGroupUsers.some((item) => item.id === user.id);
                    return (
                      <div className="messages-user-result" key={user.id}>
                        <div className="messages-avatar">{user.profile_picture ? <img src={user.profile_picture} alt="" /> : userInitial(user)}</div>
                        <div className="messages-user-copy"><strong>{userLabel(user)}</strong><span>@{user.username}</span></div>
                        {newMode === "group" ? (
                          <button type="button" className="messages-small-button" onClick={() => toggleGroupUser(user)}>{selected ? "Selected" : "Add"}</button>
                        ) : (
                          <button type="button" className="messages-small-button" onClick={() => handleStartDirect(user)} disabled={startingUserId === user.id}>{startingUserId === user.id ? "..." : "Message"}</button>
                        )}
                      </div>
                    );
                  })}
                </div>
              ) : userQuery.trim() && !userSearchLoading ? <p className="messages-muted">No people found. Try another name.</p> : <p className="messages-muted">Search for people to start chatting.</p>}
              {newMode === "group" && (
                <button type="button" className="messages-primary-button messages-create-group" onClick={handleCreateGroup} disabled={startingUserId === "group" || selectedGroupUsers.length === 0}>
                  {startingUserId === "group" ? "Creating..." : `Create group (${selectedGroupUsers.length})`}
                </button>
              )}
            </div>
          )}

          <div className="messages-list-heading">
            <h2>Your conversations</h2>
            <button type="button" onClick={loadConversations} disabled={conversationsLoading} aria-label="Refresh conversations">↻</button>
          </div>
          {conversationsLoading ? <p className="messages-muted messages-list-empty">Loading conversations...</p> : conversations.length === 0 ? (
            <div className="messages-list-empty">
              <p>No conversations yet.</p>
              <span>Start a chat or create a group.</span>
            </div>
          ) : (
            <div className="messages-conversation-list">
              {conversations.map((conversation) => {
                const other = (conversation.members || []).find((user) => user.id !== profile?.id);
                // unread_count is the server-side count for messages received by
                // the logged-in member. Do not hide it just because the latest
                // message in the conversation was sent by the current user.
                const hasUnreadIncoming = Number(conversation.unread_count) > 0;
                return (
                  <button
                    type="button"
                    key={conversation.id}
                    className={`messages-conversation${selectedConversationId === conversation.id ? " active" : ""}${hasUnreadIncoming ? " unread" : ""}`}
                    style={
                      hasUnreadIncoming && theme !== "light"
                        ? {
                            backgroundColor: "#24142d",
                            backgroundImage: "none",
                            boxShadow: "inset 4px 0 #df4dbb",
                            color: "#ffffff",
                          }
                        : undefined
                    }
                    onClick={() => { setSelectedConversationId(conversation.id); setPageError(""); }}
                  >
                    <div className="messages-avatar">{other?.profile_picture ? <img src={other.profile_picture} alt="" /> : userInitial(other || { full_name: conversation.displayTitle })}</div>
                    <div className="messages-conversation-copy">
                      <strong>{conversation.displayTitle}</strong>
                      <span>{conversation.latestMessage?.content || (conversation.type === "group" ? "Group conversation" : "Start a conversation")}</span>
                    </div>
                    <small>{shortTime(conversation.latestMessage?.created_at || conversation.updated_at)}</small>
                    {hasUnreadIncoming && (
                      <span className="messages-unread-badge" aria-label={`${conversation.unread_count} unread messages`}>
                        {Number(conversation.unread_count) > 99 ? "99+" : conversation.unread_count}
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
          )}
        </aside>

        <section className="messages-chat-panel">
          {!selectedConversation ? (
            <div className="messages-empty-chat">
              <div className="messages-empty-icon">✉</div>
              <h2>Your messages</h2>
              <p>Select a conversation or start a new chat with someone.</p>
              <button type="button" className="messages-primary-button" onClick={() => { setNewMode("direct"); setUserResults([]); }}>Start a conversation</button>
              {onOpenPeople && <button type="button" className="messages-text-button" onClick={onOpenPeople}>Find people</button>}
            </div>
          ) : (
            <>
              <div className="messages-chat-header">
                <div>
                  <span className="messages-chat-type">{selectedConversation.type === "group" ? "GROUP CHAT" : "DIRECT MESSAGE"}</span>
                  <h2>{activeTitle}</h2>
                  <p>{selectedMembers.length} {selectedMembers.length === 1 ? "member" : "members"}</p>
                </div>
                <div className="messages-chat-header-actions">
                  {selectedConversation.type === "group" && (
                    <>
                      <button type="button" className="messages-outline-button" onClick={() => { setAddingMember((value) => !value); setNewMode(null); setUserResults([]); setUserQuery(""); }}>
                        {addingMember ? "Close" : "Add people"}
                      </button>
                      <button type="button" className="messages-danger-button" onClick={handleLeaveConversation} disabled={leaving}>{leaving ? "Leaving..." : "Leave"}</button>
                    </>
                  )}
                </div>
              </div>

              {addingMember && selectedConversation.type === "group" && (
                <div className="messages-add-member-panel">
                  <form className="messages-search-form" onSubmit={startUserSearch}>
                    <input className="messages-input" value={userQuery} onChange={(event) => setUserQuery(event.target.value)} placeholder="Search people to add" />
                    <button type="submit" className="messages-primary-button" disabled={userSearchLoading}>{userSearchLoading ? "..." : "Search"}</button>
                  </form>
                  {userResults.filter((user) => !selectedMembers.some((member) => member.id === user.id)).map((user) => (
                    <div className="messages-user-result" key={user.id}>
                      <div className="messages-avatar">{user.profile_picture ? <img src={user.profile_picture} alt="" /> : userInitial(user)}</div>
                      <div className="messages-user-copy"><strong>{userLabel(user)}</strong><span>@{user.username}</span></div>
                      <button type="button" className="messages-small-button" onClick={() => handleAddMember(user)}>Add</button>
                    </div>
                  ))}
                </div>
              )}

              <div
                className="messages-thread"
                style={theme === "light" ? { background: "#ffffff", color: "#34213d" } : undefined}
                aria-live="polite"
                ref={messagesThreadRef}
                onScroll={handleThreadScroll}
              >
                {messagesLoading ? <p className="messages-muted">Loading messages...</p> : messages.length === 0 ? (
                  <div className="messages-thread-empty"><strong>No messages yet</strong><span>Send the first message to start the conversation.</span></div>
                ) : messages.map((message) => {
                  const own = isOwnMessage(message, profile);
                  return (
                    <div key={message.id} className={own ? "messages-row own" : "messages-row"}>
                      {!own && <span className="messages-sender-name">{userLabel(message.sender)}</span>}
                      <div className={own ? "messages-bubble own" : "messages-bubble"}>
                        {message.message_type === "image" && message.media_url && <img className="messages-attachment-image" src={message.media_url} alt="Shared attachment" />}
                        {message.message_type === "video" && message.media_url && <video className="messages-attachment-video" src={message.media_url} controls />}
                        {message.media_url && !["image", "video"].includes(message.message_type) && <a href={message.media_url} target="_blank" rel="noreferrer">Open attachment</a>}
                        {editingMessageId === message.id ? (
                          <div className="messages-edit-form">
                            <textarea value={editingDraft} onChange={(event) => setEditingDraft(event.target.value)} maxLength={5000} rows={2} />
                            <div><button type="button" onClick={() => { setEditingMessageId(null); setEditingDraft(""); }}>Cancel</button><button type="button" onClick={() => handleSaveEdit(message)} disabled={messageActionBusy[message.id]}>Save</button></div>
                          </div>
                        ) : message.content ? <p>{message.content}</p> : null}
                        <div className="messages-bubble-footer">
                          <time>{shortTime(message.created_at)}</time>
                          {own && <span className="messages-own-actions">
                            {message.message_type === "text" && <button type="button" onClick={() => { setEditingMessageId(message.id); setEditingDraft(message.content || ""); }}>Edit</button>}
                            <button type="button" onClick={() => handleDeleteMessage(message)} disabled={messageActionBusy[message.id]}>Delete</button>
                          </span>}
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>

              {attachment && attachmentPreview && (
                <div className="messages-attachment-preview">
                  {attachment.type.startsWith("image/") ? <img src={attachmentPreview} alt="Attachment preview" /> : <video src={attachmentPreview} controls />}
                  <span>{attachment.name}</span>
                  <button type="button" onClick={clearAttachment}>Remove</button>
                </div>
              )}
              <form className="messages-composer" onSubmit={handleSendMessage}>
                <input ref={attachmentInputRef} type="file" accept="image/jpeg,image/png,image/webp,image/gif,video/mp4,video/webm,video/quicktime" onChange={handleAttachmentSelect} hidden />
                <button type="button" className="messages-attach-button" onClick={() => attachmentInputRef.current?.click()} disabled={sending} aria-label="Attach photo or video">＋</button>
                <textarea value={messageDraft} onChange={(event) => setMessageDraft(event.target.value)} placeholder="Write a message..." maxLength={5000} rows={1} />
                <button type="submit" className="messages-send-button" disabled={sending || (!messageDraft.trim() && !attachment)}>{sending ? "Sending..." : "Send"}</button>
              </form>
              <p className="messages-footnote">Messages refresh automatically every 5 seconds. Photo and video attachments are uploaded securely.</p>
            </>
          )}
        </section>
      </section>
    </main>
  );
}
