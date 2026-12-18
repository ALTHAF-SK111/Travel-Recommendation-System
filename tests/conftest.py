import tempfile
from pathlib import Path

from config import Config

# app.py constructs its exported WSGI instance during test collection.
Config.DATABASE_URL = "sqlite:///:memory:"
_test_upload_dir = tempfile.TemporaryDirectory(prefix="destinex-test-uploads-")
Config.UPLOAD_FOLDER = Path(_test_upload_dir.name) / "uploads"
