"""Test setup: no network, no Redis, no model downloads.

Heavy ML dependencies are replaced with stubs before the app is imported,
and the app is pointed at an in-memory SQLite database and an in-memory
rate-limit / Celery broker.
"""
import os
import sys
from unittest.mock import MagicMock

os.environ["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
os.environ["CELERY_BROKER_URL"] = "memory://"
os.environ["CELERY_RESULT_BACKEND"] = "cache+memory://"
os.environ["JWT_SECRET_KEY"] = "test-jwt-secret-which-is-long-enough-32b"
os.environ["FLASK_SECRET_KEY"] = "test-secret"

for name in ("sentence_transformers", "chromadb"):
    if name not in sys.modules:
        sys.modules[name] = MagicMock()

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402


@pytest.fixture()
def app():
    from app import create_app, db

    application = create_app()
    application.config.update(TESTING=True, RATELIMIT_ENABLED=False)
    with application.app_context():
        db.drop_all()
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()
