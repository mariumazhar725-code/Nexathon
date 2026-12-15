import os
import requests
import streamlit as st

API_URL = os.getenv("API_URL", "http://127.0.0.1:8000")

st.set_page_config(page_title="ForYou AI", page_icon="✨", layout="wide")
st.title("✨ ForYou AI")
st.caption("A personalised content feed that adapts to your interests and activity.")

@st.cache_data(ttl=10)
def get_users():
    r = requests.get(f"{API_URL}/users", timeout=10)
    r.raise_for_status()
    return r.json()

def api_get(path, params=None):
    r = requests.get(f"{API_URL}{path}", params=params, timeout=15)
    r.raise_for_status()
    return r.json()

def api_post(path, payload):
    r = requests.post(f"{API_URL}{path}", json=payload, timeout=15)
    r.raise_for_status()
    return r.json()

def api_put(path, payload):
    r = requests.put(f"{API_URL}{path}", json=payload, timeout=15)
    r.raise_for_status()
    return r.json()

try:
    users = get_users()
except Exception as e:
    st.error(f"Cannot connect to API at {API_URL}. Start the FastAPI backend first. Details: {e}")
    st.stop()

user_map = {f'{u["username"]} ({u["user_id"]})': u for u in users}
selected_label = st.sidebar.selectbox("Choose demo user", list(user_map))
user = user_map[selected_label]
user_id = user["user_id"]

st.sidebar.subheader("Your interests")
available_categories = [
    "AI", "Technology", "Programming", "Sports", "Fitness",
    "Travel", "Photography", "Gaming", "Business", "Entertainment"
]
current = [x for x in str(user.get("interests", "")).split("|") if x]
selected_interests = st.sidebar.multiselect(
    "Select topics you want to see",
    available_categories,
    default=[x for x in current if x in available_categories],
)
if st.sidebar.button("Update interests", use_container_width=True):
    try:
        api_put(f"/users/{user_id}/interests", {"interests": selected_interests})
        st.cache_data.clear()
        st.sidebar.success("Interests updated. Refreshing your feed.")
        st.rerun()
    except Exception as e:
        st.sidebar.error(str(e))

limit = st.sidebar.slider("Posts in feed", 5, 20, 10)
st.subheader(f"Your feed, {user['username']}")
st.write("Ranked using interest match, past behaviour, recency, popularity and category diversity.")

try:
    payload = api_get(f"/feed/{user_id}", {"limit": limit})
    feed = payload["recommendations"]
except Exception as e:
    st.error(f"Could not load recommendations: {e}")
    st.stop()

if not feed:
    st.warning("No posts available for this user.")
else:
    for post in feed:
        with st.container(border=True):
            c1, c2 = st.columns([5, 1])
            with c1:
                st.markdown(f"### {post['title']}")
                st.caption(f"{post['category']}  •  {post['subcategory']}  •  {post['content_type']}")
            with c2:
                st.metric("Score", f"{float(post['score']):.2f}")
            st.write(post.get("description", ""))
            st.caption(f"Why this post? {post.get('reason', 'Recommended for you')}")
            st.caption(f"♥ {post['likes']:,} likes  •  ◉ {post['views']:,} views")
            b1, b2, b3, b4 = st.columns(4)
            actions = [(b1, "Like", "like"), (b2, "Comment", "comment"),
                       (b3, "Share", "share"), (b4, "Not interested", "skip")]
            for col, label, action in actions:
                if col.button(label, key=f"{post['post_id']}_{action}_{user_id}", use_container_width=True):
                    try:
                        api_post("/interactions", {
                            "user_id": user_id,
                            "post_id": post["post_id"],
                            "action": action,
                        })
                        st.success(f"'{action}' recorded. Your next feed will adapt.")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Could not save action: {e}")

st.divider()
st.caption("ForYou AI • Hackathon prototype • Demo data is synthetic.")
