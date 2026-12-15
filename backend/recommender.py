from pathlib import Path
from datetime import datetime, timezone
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
USERS_FILE = DATA / "users.csv"
POSTS_FILE = DATA / "posts.csv"
INTERACTIONS_FILE = DATA / "interactions.csv"

ACTION_WEIGHTS = {
    "view": 0.15,
    "like": 1.0,
    "comment": 1.4,
    "share": 1.8,
    "skip": -0.8,
}

def load_data():
    users = pd.read_csv(USERS_FILE).fillna("")
    posts = pd.read_csv(POSTS_FILE).fillna("")
    interactions = pd.read_csv(INTERACTIONS_FILE).fillna("")
    return users, posts, interactions

def _split_tags(value):
    return {x.strip().lower() for x in str(value).split("|") if x.strip()}

def _parse_date(value):
    try:
        dt = pd.to_datetime(value, utc=True, errors="coerce")
        if pd.isna(dt):
            return None
        return dt
    except Exception:
        return None

def get_user_profile(user_id):
    users, posts, interactions = load_data()
    matches = users[users["user_id"].astype(str) == str(user_id)]
    if matches.empty:
        raise KeyError(f"Unknown user_id: {user_id}")
    user = matches.iloc[0]
    interests = _split_tags(user.get("interests", ""))
    user_events = interactions[interactions["user_id"].astype(str) == str(user_id)]

    # Recent positive/negative actions refine the profile beyond the initial interests.
    learned = {}
    for _, event in user_events.iterrows():
        post_rows = posts[posts["post_id"].astype(str) == str(event["post_id"])]
        if post_rows.empty:
            continue
        category = str(post_rows.iloc[0]["category"]).strip().lower()
        weight = ACTION_WEIGHTS.get(str(event.get("action", "view")).lower(), 0)
        learned[category] = learned.get(category, 0.0) + weight

    return user, interests, learned

def recommend(user_id, limit=10):
    users, posts, interactions = load_data()
    user, interests, learned = get_user_profile(user_id)
    user_id = str(user_id)
    user_events = interactions[interactions["user_id"].astype(str) == user_id]

    seen_ids = set(user_events.loc[
        user_events["action"].astype(str).str.lower().isin(["view", "like", "comment", "share", "skip"]),
        "post_id"
    ].astype(str))
    # Keep viewed posts eligible at a lower score; this prevents an empty feed for small datasets.
    now = pd.Timestamp.now(tz="UTC")
    result = posts.copy()
    scores = []
    reasons = []

    max_likes = max(float(posts["likes"].max()), 1.0)
    max_views = max(float(posts["views"].max()), 1.0)

    for _, post in result.iterrows():
        category = str(post.get("category", "")).strip().lower()
        subcategory = str(post.get("subcategory", "")).strip().lower()
        tags = _split_tags(post.get("tags", ""))
        interest_match = 1.0 if category in interests else 0.0
        if subcategory in interests or tags.intersection(interests):
            interest_match = max(interest_match, 0.85)

        behaviour_raw = learned.get(category, 0.0)
        behaviour = max(0.0, min(1.0, (behaviour_raw + 2.0) / 6.0))

        created = _parse_date(post.get("created_at", ""))
        if created is None:
            recency = 0.25
        else:
            age_hours = max(0.0, (now - created).total_seconds() / 3600)
            recency = 1.0 / (1.0 + age_hours / (24.0 * 7.0))

        popularity = 0.5 * (float(post.get("likes", 0)) / max_likes) + 0.5 * (float(post.get("views", 0)) / max_views)
        # Popularity is a small tie-breaker, not the main ranking signal.
        score = 0.50 * interest_match + 0.25 * behaviour + 0.15 * recency + 0.07 * popularity + 0.03
        if str(post["post_id"]) in seen_ids:
            score *= 0.55
        if category in learned and learned[category] < -0.5:
            score *= 0.55

        reason_parts = []
        if interest_match >= 0.8:
            reason_parts.append("matches your interests")
        if behaviour > 0.55:
            reason_parts.append("similar to content you engaged with")
        if recency > 0.65:
            reason_parts.append("recent")
        if not reason_parts:
            reason_parts.append("recommended to add variety")
        scores.append(round(score, 4))
        reasons.append(", ".join(reason_parts))

    result["score"] = scores
    result["reason"] = reasons
    result = result.sort_values(["score", "created_at"], ascending=[False, False])

    # Greedy category diversification: avoid putting too many same-category posts together.
    chosen = []
    category_counts = {}
    for _, row in result.iterrows():
        cat = str(row["category"])
        if category_counts.get(cat, 0) >= 3:
            continue
        chosen.append(row)
        category_counts[cat] = category_counts.get(cat, 0) + 1
        if len(chosen) >= max(1, min(int(limit), 50)):
            break

    if len(chosen) < min(int(limit), len(result)):
        selected_ids = {str(row["post_id"]) for row in chosen}
        for _, row in result.iterrows():
            if str(row["post_id"]) not in selected_ids:
                chosen.append(row)
                if len(chosen) >= max(1, min(int(limit), 50)):
                    break

    feed = pd.DataFrame(chosen)
    return feed.to_dict(orient="records")

def update_interaction(user_id, post_id, action):
    action = str(action).lower().strip()
    if action not in ACTION_WEIGHTS:
        raise ValueError(f"action must be one of: {', '.join(ACTION_WEIGHTS)}")

    users, posts, interactions = load_data()
    if not (users["user_id"].astype(str) == str(user_id)).any():
        raise KeyError(f"Unknown user_id: {user_id}")
    if not (posts["post_id"].astype(str) == str(post_id)).any():
        raise KeyError(f"Unknown post_id: {post_id}")

    new_id = f"I{len(interactions) + 1:05d}"
    row = {
        "interaction_id": new_id,
        "user_id": str(user_id),
        "post_id": str(post_id),
        "action": action,
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="minutes"),
        "dwell_seconds": 0,
    }
    updated = pd.concat([interactions, pd.DataFrame([row])], ignore_index=True)
    updated.to_csv(INTERACTIONS_FILE, index=False)
    return row

def update_interests(user_id, interests):
    users = pd.read_csv(USERS_FILE).fillna("")
    mask = users["user_id"].astype(str) == str(user_id)
    if not mask.any():
        raise KeyError(f"Unknown user_id: {user_id}")
    clean = []
    for item in interests:
        item = str(item).strip()
        if item and item not in clean:
            clean.append(item)
    users.loc[mask, "interests"] = "|".join(clean)
    users.to_csv(USERS_FILE, index=False)
    return {"user_id": str(user_id), "interests": clean}
