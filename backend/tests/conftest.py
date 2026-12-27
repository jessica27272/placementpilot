import os
import sys

# Set env BEFORE the app imports: sqlite DB, no scheduler/indexing, unreachable LLM (tests rule-based fallbacks)
os.environ.update(DATABASE_URL="sqlite:///./test_pp.db", SCHEDULER_ENABLED="false", INDEX_ON_START="false",
                  OLLAMA_URL="http://127.0.0.1:9", CHROMA_PATH="./test_chroma")
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest  # noqa: E402

from app.db import Base, SessionLocal, engine  # noqa: E402


@pytest.fixture()
def db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    s = SessionLocal()
    yield s
    s.close()
