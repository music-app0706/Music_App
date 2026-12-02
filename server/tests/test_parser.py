import importlib

from app.ai import parser
from app.config import settings


def test_parser_imports_without_api_key(monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "")
    importlib.reload(parser)
