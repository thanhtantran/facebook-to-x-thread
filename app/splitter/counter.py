"""Bộ đếm ký tự theo đúng quy tắc trọng số của X.

Nguồn quy tắc: https://docs.x.com/fundamentals/counting-characters
  - Latin, dấu câu, ký hiệu thường : 1
  - Emoji (mọi cụm ZWJ/skin tone/cờ) : 2
  - CJK                          : 2
  - Unicode khác                 : 2  (mặc định)
  - URL                          : 23 (bất kể độ dài thật)

Ghi chú triển khai: package `twitter-text` trên PyPI hiện là port 1.x, không có
`parse_tweet` và dùng quy tắc cũ. Vì vậy module này tự cài đặt đúng bảng trọng
số ở trên (tương đương config v3 của twitter-text: dải 0x0000-0x10FF,
0x2000-0x200D, 0x2010-0x201F, 0x2032-0x2037 có trọng số 1, còn lại 2), và được
kiểm chứng bằng tests/test_counter.py.
"""

from __future__ import annotations

import re
import unicodedata

# Trọng số 1. Mọi codepoint nằm ngoài các dải này có trọng số 2.
# Đây là bản sao các dải trong twitter-text v3.json.
_WEIGHT_1_RANGES: tuple[tuple[int, int], ...] = (
    (0x0000, 0x10FF),  # Latin, Latin mở rộng, Hy Lạp, Cyrillic, Hebrew, Arabic...
    (0x2000, 0x200D),  # khoảng trắng đặc biệt, ZWJ
    (0x2010, 0x201F),  # gạch nối, trích dẫn
    (0x2032, 0x2037),  # prime, dấu chấm lửng
)

URL_WEIGHT = 23

#: Các TLD được nhận là "domain trần" (không có scheme), ví dụ `example.com/bai-viet`.
#: Giữ danh sách ngắn và cố định để kết quả đếm là tất định.
_BARE_TLDS = (
    "com|net|org|info|biz|edu|gov|io|co|dev|app|ai|me|tv|xyz|site|online|"
    "store|blog|link|page|news|vn|uk|us|jp|kr|cn|th|sg|fr|de|au|ca"
)

_URL_PATTERN = (
    r"(?:"
    r"https?://[^\s<>\"'`]+"
    r"|www\.[^\s<>\"'`]+"
    rf"|(?<![\w@./-])(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+(?:{_BARE_TLDS})\b"
    r"(?:/[^\s<>\"'`]*)?"
    r")"
)
URL_RE = re.compile(_URL_PATTERN, re.IGNORECASE)

_TRAILING_URL_PUNCT = ".,;:!?'\"`»”’…"
_BRACKETS = {")": "(", "]": "[", "}": "{"}


def normalize_for_count(text: str) -> str:
    """X đếm trên NFC; tiếng Việt dạng NFD sẽ bị đếm sai nếu bỏ qua bước này."""
    return unicodedata.normalize("NFC", text)


def _weight_of_codepoint(cp: str) -> int:
    point = ord(cp)
    for start, end in _WEIGHT_1_RANGES:
        if start <= point <= end:
            return 1
    return 2


def _is_regional_indicator(cp: str) -> bool:
    return 0x1F1E6 <= ord(cp) <= 0x1F1FF


def _is_cluster_extend(cp: str) -> bool:
    point = ord(cp)
    return (
        0x0300 <= point <= 0x036F  # dấu kết hợp
        or 0x1AB0 <= point <= 0x1AFF
        or 0x1DC0 <= point <= 0x1DFF
        or 0x20D0 <= point <= 0x20FF
        or 0xFE00 <= point <= 0xFE0F  # variation selector
        or 0xFE20 <= point <= 0xFE2F
        or 0x1F3FB <= point <= 0x1F3FF  # skin tone
        or 0xE0020 <= point <= 0xE007F  # tag (cờ phân vùng)
        or 0xE0100 <= point <= 0xE01EF
        or point == 0x20E3  # keycap
    )


def iter_clusters(text: str) -> list[tuple[int, int]]:
    """Tách text thành các grapheme cluster (đơn vị hiển thị mà người dùng thấy).

    Không dùng regex của Python (`re` không hỗ trợ \\X), nên xử lý thủ công:
    base + dấu kết hợp + variation selector + skin tone + chuỗi ZWJ.
    """
    spans: list[tuple[int, int]] = []
    i = 0
    n = len(text)
    while i < n:
        start = i
        if _is_regional_indicator(text[i]) and i + 1 < n and _is_regional_indicator(text[i + 1]):
            i += 2
            spans.append((start, i))
            continue
        i += 1
        while i < n:
            cp = text[i]
            if cp == "\u200d":  # ZWJ: gộp luôn codepoint kế tiếp
                i += 1
                if i < n:
                    i += 1
                continue
            if _is_cluster_extend(cp):
                i += 1
                continue
            break
        spans.append((start, i))
    return spans


def is_emoji_cluster(cluster: str) -> bool:
    if "\u200d" in cluster:
        return True
    for cp in cluster:
        point = ord(cp)
        if (
            0x1F000 <= point <= 0x1FAFF
            or 0x2600 <= point <= 0x27BF
            or 0x2B00 <= point <= 0x2BFF
            or 0x1F1E6 <= point <= 0x1F1FF
            or point == 0x20E3
        ):
            return True
    return False


def cluster_weight(cluster: str) -> int:
    """Trọng số của một cụm hiển thị.

    Cụm emoji luôn là 2, kể cả 👨‍👩‍👧‍👦 (4 emoji + 3 ZWJ) — nếu cộng từng
    codepoint sẽ ra 14, sai hoàn toàn.
    """
    if is_emoji_cluster(cluster):
        return 2
    return max(_weight_of_codepoint(cp) for cp in cluster)


def _trim_url(url: str) -> str:
    """Bỏ dấu câu cuối câu bị regex nuốt vào URL."""
    while url:
        last = url[-1]
        if last in _TRAILING_URL_PUNCT:
            url = url[:-1]
            continue
        if last in _BRACKETS and url.count(_BRACKETS[last]) < url.count(last):
            url = url[:-1]
            continue
        break
    return url


def find_urls(text: str) -> list[tuple[int, int]]:
    """Trả về các span URL (không tính email, không tính handle)."""
    spans: list[tuple[int, int]] = []
    for match in URL_RE.finditer(text):
        end = match.end()
        # Bỏ hậu tố dấu câu
        while end > match.start() and text[end - 1] in _TRAILING_URL_PUNCT:
            end -= 1
        while end > match.start() and text[end - 1] in _BRACKETS:
            closing = text[end - 1]
            segment = text[match.start():end]
            if segment.count(_BRACKETS[closing]) < segment.count(closing):
                end -= 1
            else:
                break
        if end <= match.start():
            continue
        # `a@example.com` hoặc `user@x.com` không phải URL trong bài đăng
        if end < len(text) and text[end] == "@":
            continue
        if match.start() > 0:
            previous = text[match.start() - 1]
            if previous == "@" or previous == "_" or previous.isalnum():
                continue
        spans.append((match.start(), end))
    return spans


def count_urls(text: str) -> int:
    return len(find_urls(normalize_for_count(text)))


def has_url(text: str) -> bool:
    return bool(find_urls(normalize_for_count(text)))


def weighted_length(text: str) -> int:
    """Độ dài có trọng số theo quy tắc X (trần 280 cho một post)."""
    if not text:
        return 0
    normalized = normalize_for_count(text)
    urls = find_urls(normalized)
    total = 0
    cursor = 0
    for start, end in urls:
        if start > cursor:
            for c_start, c_end in iter_clusters(normalized[cursor:start]):
                total += cluster_weight(normalized[cursor:start][c_start:c_end])
        total += URL_WEIGHT
        cursor = end
    if cursor < len(normalized):
        tail = normalized[cursor:]
        for c_start, c_end in iter_clusters(tail):
            total += cluster_weight(tail[c_start:c_end])
    return total


def atomic_spans(text: str) -> list[tuple[int, int]]:
    """Các span không được phép cắt: URL, email, @handle, #hashtag, cụm emoji."""
    spans = list(find_urls(text))
    for match in re.finditer(r"[\w.+-]+@[\w-]+\.[\w.-]+", text):
        spans.append((match.start(), match.end()))
    for match in re.finditer(r"[@#][\w\u00C0-\u024F\u1E00-\u1EFF]+", text):
        spans.append((match.start(), match.end()))
    for start, end in iter_clusters(text):
        cluster = text[start:end]
        if is_emoji_cluster(cluster) and end - start > 1:
            spans.append((start, end))
    spans.sort()
    merged: list[tuple[int, int]] = []
    for start, end in spans:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def would_split_atom(text: str, cut: int) -> bool:
    """Cắt tại vị trí `cut` có rơi vào giữa một span nguyên tử không."""
    return any(start < cut < end for start, end in atomic_spans(text))
