"""Fail-closed adapter for the Python twitter-cli (not the unrelated bird CLI)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

from app.config import resolve_executable
from app.x.client import XAmbiguousError, XRequestError


class TwitterCLIClient:
    backend = "twitter_cli"

    def __init__(self, settings):
        self._settings = settings
        problems = settings.cli_problems()
        if problems:
            raise XRequestError("; ".join(problems))
        self._bin = resolve_executable(settings.twitter_bin)
        if not self._bin:
            raise XRequestError("TWITTER_BIN executable not found")
        # Execute the installed Python entrypoint under its own interpreter with
        # our process-local safety shim. Shell wrappers/other implementations fail closed.
        try:
            first = Path(self._bin).read_text(encoding="utf-8").splitlines()[0]
        except (OSError, UnicodeError):
            raise XRequestError("TWITTER_BIN must be a Python entrypoint") from None
        interpreter = first.removeprefix("#!")
        if (
            not first.startswith("#!/")
            or " " in interpreter
            or "python" not in Path(interpreter).name
        ):
            raise XRequestError("TWITTER_BIN requires an absolute Python shebang")
        self._python = interpreter

    def close(self):
        pass

    def _run(self, args, *, write=False):
        error = XAmbiguousError if write else XRequestError
        # No inherited browser/config directories or application secrets. The
        # runner also replaces cookie discovery, including auth-failure fallback.
        env = {
            key: os.environ[key]
            for key in ("PATH", "SYSTEMROOT", "LANG", "SSL_CERT_FILE")
            if key in os.environ
        }
        env.update(
            TWITTER_AUTH_TOKEN=self._settings.twitter_auth_token,
            TWITTER_CT0=self._settings.twitter_ct0,
            PYTHONIOENCODING="utf-8",
        )
        with tempfile.TemporaryDirectory(prefix="x-cli-") as home:
            env.update(
                HOME=home,
                USERPROFILE=home,
                XDG_CONFIG_HOME=home,
                XDG_CACHE_HOME=home,
            )
            command = [
                self._python,
                str(Path(__file__).with_name("cli_runner.py")),
                self._bin,
                *args,
            ]
            try:
                result = subprocess.run(  # noqa: S603 - argv cố định, binary đã kiểm tra shebang
                    command,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    timeout=self._settings.twitter_timeout,
                    env=env,
                    cwd=home,
                    check=False,
                )
            except OSError:
                raise XRequestError("Unable to start twitter-cli") from None
            except (subprocess.TimeoutExpired, UnicodeError):
                raise error(
                    "twitter-cli timeout or unreadable response; manual review required"
                ) from None
        # Never include stderr/stdout/command/exception: they can contain cookies.
        try:
            payload = json.loads(result.stdout)
            if (
                result.returncode != 0
                or not isinstance(payload, dict)
                or payload.get("ok") is not True
            ):
                raise ValueError
            return payload["data"]
        except (ValueError, KeyError, TypeError):
            raise error(
                "twitter-cli did not return a confirmed result; manual review required"
            ) from None

    def create_post(self, text, reply_to=None):
        if reply_to is not None and not re.fullmatch(r"[0-9]+", reply_to):
            raise XRequestError("Invalid reply ID")
        args = ["post", "--json"]
        if reply_to:
            args += ["--reply-to", reply_to]
        data = self._run([*args, "--", text], write=True)
        if (
            not isinstance(data, dict)
            or data.get("success") is not True
            or not re.fullmatch(r"[0-9]+", str(data.get("id", "")))
        ):
            raise XAmbiguousError(
                "twitter-cli success missing valid post ID; manual review required"
            )
        return str(data["id"])

    def list_recent_posts(self, user_id, *, since_id=None, limit=20):
        # Installed Tweet schema omits parent IDs and UserTweets omits replies.
        # A text-only match could attach the wrong thread. Never infer success.
        raise XRequestError(
            "twitter-cli cannot safely reconcile replies/parent metadata; inspect X manually"
        )
