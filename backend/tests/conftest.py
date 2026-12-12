from collections.abc import Iterator

import pytest

from app.bot.models import ModelSet, get_model_set
from app.main import app


@pytest.fixture(autouse=True)
def no_ai_models() -> Iterator[None]:
    """No AI model is loaded unless a test loads some, whatever the local
    `backend/models` folder holds."""
    app.dependency_overrides[get_model_set] = lambda: ModelSet()
    yield
    app.dependency_overrides.pop(get_model_set, None)
