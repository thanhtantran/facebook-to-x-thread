"""Lấy nội dung bài Facebook công khai từ link — không đăng nhập, không cookie.

Facebook không có API công khai cho việc này trong phạm vi MVP (Graph API cần app
review và quyền đọc Page). Module này đọc trang mà Facebook trả về cho khách chưa
đăng nhập, theo thứ tự:

1. ``www.facebook.com/<bài>?_fb_noscript=1`` — bản không JavaScript. Với bài công
   khai, Facebook vẫn có thể chèn tường đăng nhập, nhưng **dữ liệu bài viết nằm
   trong JSON bootstrap** của trang (``<script type="application/json">``), kèm
   ``og:description`` để đối chiếu. Đây là đường chính và cho nội dung đầy đủ.
2. ``plugins/post.php`` (embed) — ổn định nhưng Facebook **cắt bớt** bài dài và thêm
   “See more”; chỉ dùng khi đường 1 thất bại, kèm cảnh báo.
3. ``mbasic.facebook.com`` và trang thường — dự phòng cuối.

Nguyên tắc fail-closed:

* Chỉ nhận URL Facebook do ``parse_facebook_url`` chuẩn hoá; không fetch host khác.
* Không gửi cookie đăng nhập, không giả trình duyệt: User-Agent tự khai
  (``compatible; facebook-to-x-thread``). Facebook trả 400 nếu UA khai là Chrome
  nhưng thiếu header đi kèm, nên UA tự khai là lựa chọn đúng và trung thực.
* Giới hạn thời gian và kích thước phản hồi; chặn redirect ra ngoài facebook.com.
* Không tìm thấy nội dung, gặp tường đăng nhập hay trang lỗi → ``SourceFetchError``
  để người dùng dán tay. Không bao giờ đoán hoặc ghép nội dung từ bài khác.
"""

from __future__ import annotations

import html as html_lib
import json
import re
import time
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import quote, urljoin, urlsplit

import httpx

from app.sources.facebook_url import FACEBOOK_HOSTS, parse_facebook_url
from app.splitter.normalizer import normalize

#: Phương thức lấy nội dung được ghi vào SourcePost.fetch_method.
FETCH_METHODS = (
    "facebook_noscript",
    "facebook_embed",
    "facebook_mbasic",
    "facebook_www",
)

DEFAULT_TIMEOUT = 15.0
#: Tổng thời gian cho cả một lần lấy nội dung (nhiều đường dự phòng).
TOTAL_TIMEOUT = 25.0
MAX_BYTES = 2_000_000
MAX_REDIRECTS = 3
MIN_TEXT_LENGTH = 20
_CACHE_TTL_SECONDS = 600
_CACHE_MAX_ENTRIES = 32

_USER_AGENT = "Mozilla/5.0 (compatible; facebook-to-x-thread/0.1)"
_HEADERS = {
    "User-Agent": _USER_AGENT,
    # Facebook trả 400 khi UA khai là trình duyệt nhưng thiếu header đi kèm; UA tự
    # khai + Accept HTML nhận được trang đầy đủ (đã kiểm chứng với bài công khai).
    "Accept": "text/html,application/xhtml+xml",
    "Accept-Language": "vi,en;q=0.8",
}

_REDIRECT_CODES = {301, 302, 303, 307, 308}
_VOID_TAGS = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}
#: Thẻ khối: chèn xuống dòng để giữ đoạn văn của bài viết.
_BLOCK_TAGS = {
    "address",
    "article",
    "aside",
    "blockquote",
    "dd",
    "div",
    "dl",
    "dt",
    "figcaption",
    "figure",
    "footer",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "header",
    "hr",
    "li",
    "main",
    "nav",
    "ol",
    "p",
    "pre",
    "section",
    "table",
    "td",
    "th",
    "tr",
    "ul",
}

#: Dấu hiệu Facebook không trả nội dung cho khách chưa đăng nhập.
_BLOCK_MARKERS = (
    "you must log in to continue",
    "bạn phải đăng nhập",
    "this content isn't available",
    "this content is not available",
    "nội dung này hiện không hiển thị",
    "sorry, something went wrong",
)

_TRAILING_MORE_RE = re.compile(r"\s*(?:…|\.\.\.)?\s*(?:Xem thêm|See more)\s*$", re.IGNORECASE)
_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\ufeff]")
_OG_DESCRIPTION_RE = re.compile(
    r'<meta[^>]+property=["\']og:description["\'][^>]+content=["\'](.*?)["\']',
    re.IGNORECASE | re.DOTALL,
)
_JSON_BLOB_RE = re.compile(
    r'<script[^>]*type=["\']application/json["\'][^>]*>(.*?)</script>',
    re.IGNORECASE | re.DOTALL,
)
_JSON_TEXT_RE = re.compile(r'"text"\s*:\s*"((?:[^"\\]|\\.)*)"')

_cache: dict[str, tuple[float, FetchedPost]] = {}


class SourceFetchError(RuntimeError):
    """Không lấy được nội dung; thông điệp dùng trực tiếp cho người dùng."""


@dataclass(frozen=True)
class FetchedPost:
    text: str
    canonical_url: str
    method: str
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class Extracted:
    text: str
    warning: str | None = None
    truncated: bool = False
    via: str = "dom"


class _ContainerText(HTMLParser):
    """Thu text bên trong thẻ khớp điều kiện, giữ xuống dòng theo thẻ khối và <br>."""

    def __init__(self, match) -> None:
        super().__init__(convert_charrefs=True)
        self._match = match
        self._depth = 0
        self._buffer: list[str] = []
        self._capturing = False
        self.results: list[str] = []

    def _break(self) -> None:
        if self._buffer and not self._buffer[-1].endswith("\n"):
            self._buffer.append("\n")

    def handle_starttag(self, tag: str, attrs) -> None:
        if not self._capturing:
            if self._match(tag, dict(attrs)):
                self._capturing = True
                self._depth = 1
                self._buffer = []
            return
        if tag in _VOID_TAGS:
            self._buffer.append("\n" if tag == "br" else " ")
            return
        if tag in _BLOCK_TAGS:
            self._break()
        self._depth += 1

    def handle_startendtag(self, tag: str, attrs) -> None:
        if self._capturing:
            self._buffer.append("\n" if tag == "br" else " ")

    def handle_endtag(self, tag: str) -> None:
        if not self._capturing or tag in _VOID_TAGS:
            return
        if tag in _BLOCK_TAGS:
            self._break()
        self._depth -= 1
        if self._depth <= 0:
            self.results.append("".join(self._buffer))
            self._capturing = False

    def handle_data(self, data: str) -> None:
        if self._capturing:
            self._buffer.append(data)


def _class_has(attrs: dict, name: str) -> bool:
    value = attrs.get("class") or ""
    return name in value.split()


#: Thứ tự ưu tiên: nội dung đầy đủ (noscript) trước, embed (bị cắt) sau.
_PREDICATES = (
    (
        "ad_message",
        lambda tag, attrs: tag == "div" and attrs.get("data-ad-preview") == "message",
        None,
    ),
    (
        "ad_comet_message",
        lambda tag, attrs: tag == "div" and attrs.get("data-ad-comet-preview") == "message",
        None,
    ),
    (
        "story_message",
        lambda tag, attrs: tag == "div"
        and attrs.get("data-ad-rendering-role") == "story_message",
        None,
    ),
    (
        "post_message",
        lambda tag, attrs: tag == "div" and attrs.get("data-testid") == "post_message",
        None,
    ),
    (
        "user_content",
        lambda tag, attrs: tag == "div" and _class_has(attrs, "userContent"),
        None,
    ),
    (
        "story_body",
        lambda tag, attrs: tag == "div" and _class_has(attrs, "story_body_container"),
        None,
    ),
    (
        "mbasic_story",
        lambda tag, attrs: tag == "div" and attrs.get("id") == "m_story_permalink_view",
        "Khung bài viết trên mbasic có thể kèm tên tác giả và thời gian — kiểm tra lại.",
    ),
)


def _clean_text(raw: str) -> str:
    text = _ZERO_WIDTH_RE.sub("", raw)
    text = normalize(text)
    text = _TRAILING_MORE_RE.sub("", text)
    return text.strip()


def _looks_truncated(raw: str) -> bool:
    """Facebook cắt bài dài trong bản embed và chèn “See more”/dấu ba chấm."""

    if re.search(r"(?:Xem thêm|See more)\s*$", raw, re.IGNORECASE):
        return True
    if re.search(r"[\wÀ-ỹ]…|…[\wÀ-ỹ]", raw):
        return True
    # Bản embed cũ cắt giữa từ bằng ba dấu chấm ASCII, ví dụ “tok...en”.
    return bool(re.search(r"[\wÀ-ỹ]\.{3}[\wÀ-ỹ]", raw))


def _extract_from_dom(html: str) -> Extracted | None:
    """Tìm khung bài viết trong HTML (bản embed hoặc trang còn nội dung)."""

    for _name, predicate, warning in _PREDICATES:
        parser = _ContainerText(predicate)
        parser.feed(html)
        parser.close()
        for candidate in parser.results:
            text = _clean_text(candidate)
            if len(text) >= MIN_TEXT_LENGTH:
                return Extracted(
                    text=text,
                    warning=warning,
                    truncated=_looks_truncated(candidate),
                    via="dom",
                )
    return None


def _flat(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _extract_from_json(html: str) -> Extracted | None:
    """Đọc nội dung từ JSON bootstrap của trang permalink.

    Khi Facebook chèn tường đăng nhập, HTML không còn khung bài viết nhưng dữ liệu
    bài (kể cả bài dài) vẫn nằm trong ``<script type="application/json">``. Ta lấy
    ``og:description`` làm mốc rồi chọn chuỗi ``"text"`` dài nhất bắt đầu bằng mốc
    đó — nhờ vậy không nhầm với bài liên quan hay bình luận.
    """

    meta = _OG_DESCRIPTION_RE.search(html)
    if meta is None:
        return None
    marker = _flat(html_lib.unescape(meta.group(1)))
    if len(marker) < MIN_TEXT_LENGTH:
        return None
    prefix = marker[:60]

    best: str | None = None
    for blob in _JSON_BLOB_RE.findall(html):
        for raw in _JSON_TEXT_RE.findall(blob):
            try:
                value = json.loads(f'"{raw}"')
            except ValueError:
                continue
            if not isinstance(value, str) or len(value) < MIN_TEXT_LENGTH:
                continue
            if not _flat(value).startswith(prefix):
                continue
            if best is None or len(value) > len(best):
                best = value
    if best is None:
        return None

    text = _clean_text(best)
    if len(text) < MIN_TEXT_LENGTH:
        return None
    return Extracted(text=text, via="json")


def extract_post_text(html: str) -> Extracted | None:
    """Trả nội dung bài viết đầu tiên tìm thấy (khung HTML trước, JSON sau)."""

    return _extract_from_dom(html) or _extract_from_json(html)


def _is_blocked_page(html: str) -> bool:
    folded = html.casefold()
    return any(marker in folded for marker in _BLOCK_MARKERS)


def _with_param(url: str, param: str) -> str:
    separator = "&" if urlsplit(url).query else "?"
    return f"{url}{separator}{param}"


def _targets(canonical_url: str) -> list[tuple[str, str]]:
    parts = urlsplit(canonical_url)
    path = parts.path or "/"
    if parts.query:
        path = f"{path}?{parts.query}"
    embed = (
        "https://www.facebook.com/plugins/post.php?href="
        + quote(canonical_url, safe="")
        + "&show_text=true&width=500"
    )
    return [
        ("facebook_noscript", _with_param(canonical_url, "_fb_noscript=1")),
        ("facebook_embed", embed),
        ("facebook_mbasic", f"https://mbasic.facebook.com{path}"),
        ("facebook_www", canonical_url),
    ]


def _read_capped(response: httpx.Response) -> str:
    chunks: list[bytes] = []
    total = 0
    for chunk in response.iter_bytes():
        total += len(chunk)
        if total > MAX_BYTES:
            raise SourceFetchError(
                "Trang Facebook trả về quá lớn để xử lý — hãy dán nội dung bằng tay."
            )
        chunks.append(chunk)
    encoding = response.charset_encoding or "utf-8"
    try:
        return b"".join(chunks).decode(encoding, errors="replace")
    except LookupError:
        return b"".join(chunks).decode("utf-8", errors="replace")


def _get_html(
    client: httpx.Client, url: str, timeout: float | None = None
) -> tuple[int, str]:
    """GET có giới hạn chuyển hướng và kích thước; chỉ cho phép host Facebook."""

    current = url
    for _ in range(MAX_REDIRECTS + 1):
        # Gửi kèm header của mình ở từng request: client do bên ngoài truyền vào có
        # thể không có UA/Accept, và Facebook trả 400 khi UA khai là trình duyệt mà
        # thiếu header đi kèm.
        with client.stream("GET", current, timeout=timeout, headers=_HEADERS) as response:
            if response.status_code in _REDIRECT_CODES:
                location = response.headers.get("location")
                if not location:
                    raise SourceFetchError(
                        "Facebook chuyển hướng không hợp lệ — hãy dán tay."
                    )
                current = urljoin(current, location)
                host = (urlsplit(current).hostname or "").lower()
                if host not in FACEBOOK_HOSTS:
                    raise SourceFetchError(
                        "Facebook chuyển hướng ra ngoài facebook.com — không tải để an toàn."
                    )
                continue
            return response.status_code, _read_capped(response)
    raise SourceFetchError("Facebook chuyển hướng quá nhiều lần — hãy dán nội dung bằng tay.")


def fetch_facebook_post(
    raw_url: str,
    *,
    client: httpx.Client | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    use_cache: bool = True,
) -> FetchedPost:
    """Lấy nội dung một bài Facebook công khai.

    Ném ``ValueError`` khi URL không phải Facebook, ``SourceFetchError`` khi không
    lấy được nội dung (kèm hướng dẫn cho người dùng).
    """

    ref = parse_facebook_url(raw_url)
    if ref.kind in {"group", "video"} or not ref.supported:
        raise SourceFetchError(
            ref.note or "Loại bài này không lấy tự động được — hãy dán nội dung bằng tay."
        )

    now = time.monotonic()
    if use_cache:
        cached = _cache.get(ref.canonical_url)
        if cached and now - cached[0] < _CACHE_TTL_SECONDS:
            return cached[1]

    owns_client = client is None
    http = client or httpx.Client(
        timeout=httpx.Timeout(timeout),
        headers=_HEADERS,
        follow_redirects=False,
    )

    reasons: list[str] = []
    truncated_only: FetchedPost | None = None
    deadline = time.monotonic() + TOTAL_TIMEOUT
    try:
        for method, url in _targets(ref.canonical_url):
            remaining = deadline - time.monotonic()
            if remaining <= 1:
                reasons.append(f"{method}: hết thời gian chờ")
                break
            try:
                status, html = _get_html(
                    http, url, timeout=min(DEFAULT_TIMEOUT, remaining)
                )
            except SourceFetchError as exc:
                reasons.append(f"{method}: {exc}")
                continue
            except httpx.HTTPError:
                reasons.append(f"{method}: không kết nối được tới Facebook")
                continue

            found = extract_post_text(html)
            if found is not None:
                warnings = [
                    "Nội dung lấy tự động từ Facebook — đối chiếu lại trước khi đăng."
                ]
                if found.warning:
                    warnings.append(found.warning)
                if found.truncated:
                    warnings.append(
                        "Facebook có thể đã rút gọn bài viết này (See more) — "
                        "đối chiếu với bài gốc trước khi đăng."
                    )
                    if truncated_only is None:
                        truncated_only = FetchedPost(
                            text=found.text,
                            canonical_url=ref.canonical_url,
                            method=method,
                            warnings=tuple(warnings),
                        )
                    reasons.append(f"{method}: chỉ có bản rút gọn")
                    continue
                post = FetchedPost(
                    text=found.text,
                    canonical_url=ref.canonical_url,
                    method=method,
                    warnings=tuple(warnings),
                )
                if use_cache:
                    _cache[ref.canonical_url] = (now, post)
                    while len(_cache) > _CACHE_MAX_ENTRIES:
                        _cache.pop(next(iter(_cache)))
                return post

            if _is_blocked_page(html):
                reasons.append(f"{method}: Facebook yêu cầu đăng nhập (mã {status})")
            else:
                reasons.append(f"{method}: không thấy nội dung bài viết (mã {status})")
    finally:
        if owns_client:
            http.close()

    if truncated_only is not None:
        return truncated_only

    detail = reasons[0] if reasons else "không rõ nguyên nhân"
    raise SourceFetchError(
        "Không lấy được nội dung bài viết này. "
        f"({detail}) Facebook thường chặn máy chủ lạ hoặc bài để chế độ riêng tư; "
        "hãy mở bài viết trên trình duyệt rồi dán nội dung bằng tay. "
        "Chẩn đoán: python -m scripts.probe_facebook <link>"
    )


def clear_cache() -> None:
    _cache.clear()
