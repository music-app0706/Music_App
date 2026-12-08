import importlib

from app.ai import parser
from app.config import settings


def test_parser_imports_without_api_key(monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "")
    importlib.reload(parser)


def test_gemini_input_puts_typed_artists_first():
    assert parser.gemini_input("something to dance to", ["Fela Kuti"]) == (
        "Artists the user typed: Fela Kuti\nRequest: something to dance to"
    )


def test_gemini_input_without_artists_is_just_the_request():
    assert parser.gemini_input("rainy night") == "rainy night"
    assert parser.gemini_input("rainy night", []) == "rainy night"
