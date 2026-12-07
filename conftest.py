import base64
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Cấu hình thử nghiệm phải được đặt TRƯỚC khi bất kỳ module app.* nào import config.
_TMP = Path(tempfile.mkdtemp(prefix="fbx-test-"))
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite:///" + str(_TMP / "test.db").replace("\\", "/")
os.environ["APP_SECRET_KEY"] = "test-secret-key-not-for-production"
os.environ["ENCRYPTION_KEY"] = base64.urlsafe_b64encode(b"0" * 32).decode("ascii")
os.environ["ADMIN_USERNAME"] = "admin"
os.environ["AUTO_PUBLISH"] = "true"

from app.security import hash_password  # noqa: E402

TEST_PASSWORD = "test-password-123"
os.environ["ADMIN_PASSWORD_HASH"] = hash_password(TEST_PASSWORD)
