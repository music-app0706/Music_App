from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings

# The connection to Postgres. Nothing connects until the first query, so
# importing this file is safe even when no database is running (like in CI).
engine = create_engine(settings.database_url, pool_pre_ping=True)

# Makes a new session. A session is one "conversation" with the database:
# you make changes, then save them all at once with commit().
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    """Every table class in models.py builds on this."""


def get_db() -> Iterator[Session]:
    """Give an endpoint a database session, and close it when the request ends.

    Use it in an endpoint like this:
        def my_endpoint(db: Session = Depends(get_db)): ...
    """
    with SessionLocal() as session:
        yield session
