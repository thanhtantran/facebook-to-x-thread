"""Private subprocess entrypoint for the supported Python twitter-cli.

Never run this directly: the adapter supplies an isolated HOME and explicit cookies.
Patches are process-local; installed CLI files/configuration are never modified.
"""
import os
import runpy
import sys
from pathlib import Path

# Avoid shadowing the installed twitter_cli package with our adapter filename.
sys.path = [p for p in sys.path if Path(p).resolve() != Path(__file__).parent]

# User installs live outside isolated HOME; locate packages, never credentials.
for site in (Path(sys.argv[1]).resolve().parent.parent / "lib").glob("python*/site-packages"):
    sys.path.append(str(site))

import twitter_cli.auth as auth  # noqa: E402 - phải import sau khi vá sys.path
from twitter_cli.client import TwitterClient, _url_fetch  # noqa: E402
from twitter_cli.graphql import _resolve_query_id  # noqa: E402


def explicit_cookies():
    token = os.environ.get("TWITTER_AUTH_TOKEN", "")
    ct0 = os.environ.get("TWITTER_CT0", "")
    if not token or not ct0:
        raise RuntimeError("Explicit CLI credentials required")
    return {"auth_token": token, "ct0": ct0}


def single_post(self, operation_name, variables, features=None):
    # No stale-query retry, rate-limit retry or transport retry for mutations.
    query_id = _resolve_query_id(operation_name, prefer_fallback=True, url_fetch_fn=_url_fetch)
    body = {"variables": variables, "queryId": query_id}
    if features:
        body["features"] = features
    self._max_retries = 0
    return self._api_request(
        f"https://x.com/i/api/graphql/{query_id}/{operation_name}",
        method="POST", body=body,
    )


auth.get_cookies = explicit_cookies
TwitterClient._graphql_post = single_post
entrypoint = sys.argv.pop(1)
sys.argv[0] = entrypoint
runpy.run_path(entrypoint, run_name="__main__")
