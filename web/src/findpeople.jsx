import { useCallback, useEffect, useState } from "react";
import { followsAPI, usersAPI } from "./api";
import "./findpeople.css";

function initials(user) {
  const value = user?.full_name || user?.username || "V";
  return value.trim().slice(0, 1).toUpperCase();
}

export default function FindPeople({ profile, onFollowingChange, onOpenProfile }) {
  const [searchText, setSearchText] = useState("");
  const [activeQuery, setActiveQuery] = useState("");
  const [people, setPeople] = useState([]);
  const [followingMap, setFollowingMap] = useState({});
  const [followBusy, setFollowBusy] = useState({});
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState("");
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const pageSize = 12;

  const loadPeople = useCallback(async (query, pageNumber = 1, append = false) => {
    if (append) setLoadingMore(true);
    else setLoading(true);
    setError("");

    try {
      const result = query
        ? await usersAPI.searchUsers(query, pageNumber, pageSize)
        : await usersAPI.listUsers(pageNumber, pageSize);

      const found = (result?.users || []).filter(
        (user) => user.id !== profile?.id
      );

      setPeople((current) => append ? [...current, ...found] : found);
      setTotal(result?.total ?? found.length);
      setPage(pageNumber);

      const statuses = await Promise.all(
        found.map(async (user) => {
          try {
            await followsAPI.getMyFollowStatus(user.id);
            return [user.id, true];
          } catch (statusError) {
            // The status endpoint returns 404 when the current user is not following this person.
            return [user.id, false];
          }
        })
      );

      setFollowingMap((current) => ({
        ...current,
        ...Object.fromEntries(statuses),
      }));
    } catch (loadError) {
      setError(loadError.message || "Unable to load people right now.");
    } finally {
      setLoading(false);
      setLoadingMore(false);
    }
  }, [profile?.id]);

  useEffect(() => {
    loadPeople("", 1, false);
  }, [loadPeople]);

  const handleSearch = async (event) => {
    event.preventDefault();
    const query = searchText.trim();
    setActiveQuery(query);
    await loadPeople(query, 1, false);
  };

  const handleClearSearch = async () => {
    setSearchText("");
    setActiveQuery("");
    await loadPeople("", 1, false);
  };

  const handleLoadMore = () => {
    if (!loadingMore && people.length < total) {
      loadPeople(activeQuery, page + 1, true);
    }
  };

  const handleToggleFollow = async (user) => {
    if (followBusy[user.id]) return;
    const isFollowing = Boolean(followingMap[user.id]);
    setFollowBusy((current) => ({ ...current, [user.id]: true }));
    setError("");

    try {
      if (isFollowing) {
        await followsAPI.unfollowUser(user.id);
        setFollowingMap((current) => ({ ...current, [user.id]: false }));
        onFollowingChange?.(-1);
      } else {
        await followsAPI.followUser(user.id);
        setFollowingMap((current) => ({ ...current, [user.id]: true }));
        onFollowingChange?.(1);
      }
    } catch (followError) {
      setError(followError.message || "Unable to update follow status.");
    } finally {
      setFollowBusy((current) => ({ ...current, [user.id]: false }));
    }
  };

  return (
    <main className="find-people-page">
      <div className="find-people-heading">
        <div>
          <span className="feed-eyebrow">GROW YOUR COMMUNITY</span>
          <h1>Find People</h1>
          <p className="muted">Discover people, connect and grow your Vibely community.</p>
        </div>
        
      </div>

      <section className="home-panel find-people-search-panel">
        <form className="find-people-search" onSubmit={handleSearch}>
          <input
            type="search"
            value={searchText}
            onChange={(event) => setSearchText(event.target.value)}
            placeholder="Search by name or username..."
            aria-label="Search people by name or username"
          />
          <button type="submit" disabled={loading || !searchText.trim()}>
            {loading ? "Searching..." : "Search"}
          </button>
          {activeQuery && (
            <button type="button" className="find-people-clear" onClick={handleClearSearch} disabled={loading}>
              Clear
            </button>
          )}
        </form>
      </section>

      {error && (
        <div className="home-error" role="alert">
          {error}
          <button type="button" onClick={() => setError("")}>×</button>
        </div>
      )}

      <div className="find-people-section-heading">
        <div>
          <span className="feed-eyebrow">VIBELY COMMUNITY</span>
          <h2>{activeQuery ? `Results for “${activeQuery}”` : "People you can connect with"}</h2>
        </div>
        <button
          className="refresh-button"
          type="button"
          onClick={() => loadPeople(activeQuery, 1, false)}
          disabled={loading}
        >
          {loading ? "Loading..." : "Refresh"}
        </button>
      </div>

      {loading ? (
        <div className="home-panel feed-state">Finding people...</div>
      ) : people.length === 0 ? (
        <div className="home-panel feed-state">
          <h2>{activeQuery ? "No people found" : "No other users yet"}</h2>
          <p>{activeQuery ? "Try another name or username." : "When more people join Vibely, they will appear here."}</p>
        </div>
      ) : (
        <div className="find-people-grid">
          {people.map((user) => (
            <article
              className="home-panel find-person-card"
              key={user.id}
              role={onOpenProfile ? "button" : undefined}
              tabIndex={onOpenProfile ? 0 : undefined}
              aria-label={onOpenProfile ? `Open ${user.full_name || user.username}'s profile` : undefined}
              style={onOpenProfile ? { cursor: "pointer" } : undefined}
              onClick={() => onOpenProfile?.(user.id)}
              onKeyDown={(event) => {
                if (onOpenProfile && (event.key === "Enter" || event.key === " ")) {
                  event.preventDefault();
                  onOpenProfile(user.id);
                }
              }}
            >
              <div className="home-avatar find-person-avatar">
                {user.profile_picture ? (
                  <img src={user.profile_picture} alt={`${user.username}'s profile`} />
                ) : (
                  initials(user)
                )}
              </div>
              <div className="find-person-details">
                <h3>
                  {user.full_name || user.username}
                  {user.is_verified && <span className="find-person-verified" title="Verified">✓</span>}
                </h3>
                <p className="find-person-username">@{user.username}</p>
                {user.bio && <p className="find-person-bio">{user.bio}</p>}
              </div>
              <button
                type="button"
                className={followingMap[user.id] ? "follow-button following" : "follow-button"}
                onClick={(event) => { event.stopPropagation(); handleToggleFollow(user); }}
                disabled={followBusy[user.id]}
              >
                {followBusy[user.id]
                  ? "Please wait..."
                  : followingMap[user.id]
                    ? "Following"
                    : "Follow"}
              </button>
            </article>
          ))}
        </div>
      )}

      {!loading && people.length > 0 && people.length < total && (
        <div className="find-people-load-more-wrap">
          <button className="refresh-button" type="button" onClick={handleLoadMore} disabled={loadingMore}>
            {loadingMore ? "Loading..." : "Load more people"}
          </button>
        </div>
      )}
    </main>
  );
}
