"""Client X API v2 (user context).

Phân loại lỗi là phần quan trọng nhất ở đây: retry một post đã thực sự được tạo
sẽ tạo bài trùng. Vì vậy `XAmbiguousError` (đọc timeout sau khi đã gửi) KHÔNG
được retry mù — nó phải đi qua bước đối soát.
"""

from __future__ import annotations

from typing import Self

import httpx

API_BASE = "https://api.x.com/2"


class XError(RuntimeError):
    """Lỗi chung từ X API."""


class XAuthError(XError):
    """401 — token hết hạn/không hợp lệ, cần refresh hoặc kết nối lại."""


class XPermissionError(XError):
    """403 — thiếu quyền hoặc bị chặn."""


class XRequestError(XError):
    """400 — request/nội dung không hợp lệ. Không retry."""


class XRateLimitError(XError):
    """429 — vượt rate limit. `retry_after` tính bằng giây."""

    def __init__(self, message: str, retry_after: float) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class XTransientError(XError):
    """5xx hoặc lỗi kết nối trước khi gửi — an toàn để retry."""


class XAmbiguousError(XError):
    """Đã gửi request nhưng không biết kết quả (read timeout, mất kết nối giữa chừng).

    Tuyệt đối không retry trực tiếp: phải đối soát xem post đã được tạo chưa.
    """


def _retry_after_from(response: httpx.Response) -> float:
    header = response.headers.get("retry-after")
    if header:
        try:
            return max(0.0, float(header))
        except ValueError:
            pass
    reset = response.headers.get("x-rate-limit-reset")
    if reset:
        try:
            import time

            return max(0.0, float(reset) - time.time())
        except ValueError:
            pass
    return 60.0


def _error_message(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return response.text[:300]
    if isinstance(payload, dict):
        detail = payload.get("detail") or payload.get("title")
        errors = payload.get("errors")
        if errors:
            first = errors[0] if isinstance(errors, list) else errors
            if isinstance(first, dict):
                detail = first.get("message") or detail
        return str(detail or payload)[:300]
    return str(payload)[:300]


class XClient:
    backend = "api"

    def __init__(
        self,
        access_token: str,
        *,
        http: httpx.Client | None = None,
        timeout: float = 15.0,
    ) -> None:
        self._owns_http = http is None
        self._http = http or httpx.Client(timeout=timeout)
        self._headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        }

    def close(self) -> None:
        if self._owns_http:
            self._http.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

    # ------------------------------------------------------------------ public
    def create_post(self, text: str, reply_to: str | None = None) -> str:
        """Tạo một post (hoặc reply). Trả về id của post vừa tạo."""
        payload: dict = {"text": text}
        if reply_to:
            payload["reply"] = {"in_reply_to_tweet_id": reply_to}
        try:
            response = self._http.post(
                f"{API_BASE}/tweets", json=payload, headers=self._headers
            )
        except httpx.ConnectTimeout as exc:
            raise XTransientError("Không kết nối được tới X (connect timeout)") from exc
        except httpx.ConnectError as exc:
            raise XTransientError("Không kết nối được tới X") from exc
        except (httpx.ReadTimeout, httpx.WriteTimeout, httpx.RemoteProtocolError) as exc:
            raise XAmbiguousError("Timeout khi chờ X phản hồi — chưa rõ đã tạo hay chưa") from exc
        except httpx.HTTPError as exc:
            raise XTransientError(f"Lỗi mạng: {exc}") from exc

        if response.status_code in (200, 201):
            try:
                data = response.json().get("data") or {}
                post_id = data.get("id")
            except (ValueError, AttributeError):
                raise XAmbiguousError(
                    "X returned malformed success; reconcile before retry"
                ) from None
            if not post_id:
                raise XAmbiguousError("X trả 2xx nhưng không có id — cần đối soát")
            return str(post_id)
        self._raise_for_status(response)

    def me(self) -> dict:
        response = self._http.get(f"{API_BASE}/users/me", headers=self._headers)
        if response.status_code != 200:
            self._raise_for_status(response)
        return response.json().get("data") or {}

    def list_recent_posts(
        self, user_id: str, *, since_id: str | None = None, limit: int = 20
    ) -> list[dict]:
        """Đọc post của chính mình — dùng để đối soát trạng thái UNKNOWN.

        owned read: $0.001/resource, rẻ hơn nhiều so với đăng trùng.
        """
        params: dict = {
            "max_results": max(5, min(limit, 100)),
            "tweet.fields": "created_at,referenced_tweets,author_id",
        }
        if since_id:
            params["since_id"] = since_id
        response = self._http.get(
            f"{API_BASE}/users/{user_id}/tweets", params=params, headers=self._headers
        )
        if response.status_code != 200:
            self._raise_for_status(response)
        posts = response.json().get("data") or []
        for post in posts:
            # API omits this requested field for roots with no references.
            post.setdefault("referenced_tweets", [])
        return posts

    # ----------------------------------------------------------------- private
    def _raise_for_status(self, response: httpx.Response) -> None:
        status = response.status_code
        message = _error_message(response)
        if status == 401:
            raise XAuthError(f"X từ chối token (401): {message}")
        if status == 403:
            raise XPermissionError(f"Thiếu quyền đăng bài (403): {message}")
        if status == 429:
            raise XRateLimitError("Vượt rate limit của X (429)", _retry_after_from(response))
        if 500 <= status < 600:
            raise XTransientError(f"X trả lỗi {status}: {message}")
        if 400 <= status < 500:
            raise XRequestError(f"Request không hợp lệ ({status}): {message}")
        raise XError(f"Phản hồi không mong đợi từ X ({status}): {message}")
