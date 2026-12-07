"""Sinh ENCRYPTION_KEY (32 byte, base64) cho .env."""

from __future__ import annotations

import base64
import os

if __name__ == "__main__":
    print(base64.urlsafe_b64encode(os.urandom(32)).decode("ascii"))
