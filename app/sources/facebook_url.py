"""Nhận diện và chuẩn hoá URL Facebook.

Module này chỉ phân tích cú pháp: không gọi mạng, không scrape. Việc đọc nội dung
bài công khai nằm ở ``app.sources.facebook_fetch`` và chỉ chạy khi người dùng bấm
“Lấy nội dung”.
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

FACEBOOK_HOSTS = {
    "facebook.com",
    "www.facebook.com",
    "m.facebook.com",
    "mbasic.facebook.com",
    "mobile.facebook.com",
    "web.facebook.com",
    "fb.com",
    "www.fb.com",
    "fb.watch",
}

#: Tham số được giữ lại khi chuẩn hoá URL (các tham số khác là tracking).
_KEEP_PARAMS = {"story_fbid", "id", "fbid", "v", "set"}

_VIDEO_SEGMENTS = {"videos", "video", "reel", "reels", "watch", "live"}


@dataclass(frozen=True)
class FacebookRef:
    canonical_url: str
    post_id: str | None
    kind: str  # text | photo | video | group | share | unknown
    supported: bool  # False = ngoài phạm vi tự động của v1
    note: str | None = None


def _canonical(host: str, path: str, query: list[tuple[str, str]]) -> str:
    kept = [(k, v) for k, v in query if k in _KEEP_PARAMS]
    return urlunsplit(("https", "www.facebook.com", path, urlencode(kept), ""))


def parse_facebook_url(raw: str) -> FacebookRef:
    raw = (raw or "").strip()
    if not raw:
        raise ValueError("URL rỗng")
    if not raw.lower().startswith(("http://", "https://")):
        raw = "https://" + raw
    parts = urlsplit(raw)
    host = (parts.hostname or "").lower()
    if host not in FACEBOOK_HOSTS:
        raise ValueError(f"Không phải URL Facebook: {host or raw}")

    path = parts.path or "/"
    if len(path) > 1:
        path = path.rstrip("/")
    query = parse_qsl(parts.query, keep_blank_values=True)
    params = dict(query)
    segments = [seg for seg in path.split("/") if seg]

    if host == "fb.watch":
        return FacebookRef(
            canonical_url=urlunsplit(("https", "fb.watch", path, "", "")),
            post_id=None,
            kind="video",
            supported=False,
            note="fb.watch thường là video — ngoài phạm vi của v1",
        )

    if segments and segments[0] in {"groups"}:
        post_id = segments[-1] if len(segments) >= 4 and segments[-2] == "posts" else None
        return FacebookRef(
            canonical_url=_canonical(host, path, query),
            post_id=post_id,
            kind="group",
            supported=False,
            note="Bài trong group không lấy tự động được — hãy dán nội dung",
        )

    if segments and segments[0] in {"permalink.php", "story.php"}:
        post_id = params.get("story_fbid")
        return FacebookRef(
            canonical_url=_canonical(host, "/permalink.php", query),
            post_id=post_id,
            kind="text",
            supported=True,
        )

    if len(segments) >= 2 and segments[0] == "share":
        return FacebookRef(
            canonical_url=_canonical(host, path, []),
            post_id=segments[-1],
            kind="share",
            supported=True,
            note="Link chia sẻ — cần mở trên Facebook để lấy nội dung gốc",
        )

    for kind_segment in _VIDEO_SEGMENTS & set(segments):
        idx = segments.index(kind_segment)
        post_id = segments[idx + 1] if len(segments) > idx + 1 else None
        return FacebookRef(
            canonical_url=_canonical(host, path, query),
            post_id=post_id,
            kind="video",
            supported=False,
            note="Video không nằm trong phạm vi văn bản của v1",
        )

    if "photos" in segments:
        idx = segments.index("photos")
        tail = segments[idx + 1 :]
        post_id = params.get("fbid") or (tail[-1] if tail else None)
        return FacebookRef(
            canonical_url=_canonical(host, path, query),
            post_id=post_id,
            kind="photo",
            supported=True,
        )

    if "posts" in segments:
        idx = segments.index("posts")
        post_id = segments[idx + 1] if len(segments) > idx + 1 else None
        return FacebookRef(
            canonical_url=_canonical(host, path, query),
            post_id=post_id,
            kind="text",
            supported=True,
        )

    return FacebookRef(
        canonical_url=_canonical(host, path, query),
        post_id=params.get("story_fbid"),
        kind="unknown",
        supported=True,
        note="Không nhận ra dạng URL — vẫn lưu để truy vết",
    )
