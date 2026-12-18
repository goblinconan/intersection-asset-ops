import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_cors_origins_parsed_from_comma_string() -> None:
    settings = Settings(cors_origins="http://localhost:5173, http://127.0.0.1:5173")
    assert settings.cors_origins == ["http://localhost:5173", "http://127.0.0.1:5173"]


def test_non_postgres_url_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(database_url="sqlite:///./test.db")
