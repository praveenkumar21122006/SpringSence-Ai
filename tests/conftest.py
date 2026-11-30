import os
import pytest
from fastapi.testclient import TestClient

os.environ["SPRINTSENSE_DATABASE_URL"] = "sqlite:///./test_sprintsense.db"

from backend.database.db import engine
from backend.database.models import Base
from backend.main import app

@pytest.fixture
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with TestClient(app) as test_client:
        yield test_client
