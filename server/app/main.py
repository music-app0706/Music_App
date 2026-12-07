from fastapi import FastAPI

from app.api import playlist, saved_playlists

app = FastAPI(title="Music App API", version="0.1.0")

app.include_router(playlist.router)
app.include_router(saved_playlists.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
