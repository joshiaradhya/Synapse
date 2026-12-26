import pytest
from pydantic import ValidationError

from backend.app.schemas.memory import MemoryCreate


def test_valid_memory():
    memory = MemoryCreate(
        title="Learning Python",
        content="I am learning FastAPI",
        category="Learning"
    )

    assert memory.title == "Learning Python"
    assert memory.category == "Learning"


def test_invalid_short_title():
    with pytest.raises(ValidationError):
        MemoryCreate(
            title="AI",
            content="I am learning FastAPI",
            category="Learning"
        )


def test_invalid_category_bounds():
    with pytest.raises(ValidationError):
        MemoryCreate(
            title="Learning Python",
            content="I am learning FastAPI",
            category=""
        )

    with pytest.raises(ValidationError):
        MemoryCreate(
            title="Learning Python",
            content="I am learning FastAPI",
            category="a" * 51
        )