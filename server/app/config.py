from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")
    listenbrainz_token: str = ""
    gemini_api_key: str = ""
    # Where the Postgres database is. The default matches docker-compose.yml,
    # so it works when you run the API yourself and the database in Docker.
    # Inside Docker, docker-compose.yml sets DATABASE_URL to point at "db".
    database_url: str = "postgresql+psycopg://music:music@localhost:5432/music_app"
    # How many playlists one IP can make per hour (see app/api/rate_limit.py).
    # 0 turns the limit off.
    playlists_per_hour: int = 20


settings = Settings()
