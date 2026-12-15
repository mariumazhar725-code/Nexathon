from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from backend.recommender import load_data, recommend, update_interaction, update_interests

app = FastAPI(
    title="ForYou AI Recommendation API",
    description="Personalised content recommendation engine for the ForYou AI hackathon.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class InteractionInput(BaseModel):
    user_id: str
    post_id: str
    action: str = Field(description="view, like, comment, share, or skip")

class PreferencesInput(BaseModel):
    interests: list[str]

@app.get("/")
def home():
    return {"message": "ForYou AI API is running", "docs": "/docs"}

@app.get("/health")
def health():
    return {"status": "ok"}

@app.get("/users")
def list_users():
    users, _, _ = load_data()
    return users.to_dict(orient="records")

@app.get("/posts")
def list_posts(category: str | None = None):
    _, posts, _ = load_data()
    if category:
        posts = posts[posts["category"].str.lower() == category.lower()]
    return posts.to_dict(orient="records")

@app.get("/feed/{user_id}")
def get_feed(user_id: str, limit: int = Query(default=10, ge=1, le=50)):
    try:
        return {"user_id": user_id, "recommendations": recommend(user_id, limit)}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Recommendation error: {exc}")

@app.post("/interactions")
def create_interaction(payload: InteractionInput):
    try:
        saved = update_interaction(payload.user_id, payload.post_id, payload.action)
        return {"message": "Interaction saved; recommendations will adapt.", "interaction": saved}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

@app.put("/users/{user_id}/interests")
def change_interests(user_id: str, payload: PreferencesInput):
    try:
        return update_interests(user_id, payload.interests)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
