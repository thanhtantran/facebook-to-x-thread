"""Kiểm tra thread trước khi cho phép publish (spec §5.5)."""

from __future__ import annotations

import re

from app.splitter.counter import (
    find_urls,
    is_emoji_cluster,
    iter_clusters,
    weighted_length,
)
from app.splitter.numbering import strip_suffix

_DANGLING = {"\u200d", "\ufe0f", "\u20e3"}


class SplitValidationError(ValueError):
    """Thread không đạt điều kiện để publish."""


def _compact(text: str) -> str:
    """Bỏ toàn bộ khoảng trắng — dùng để đối chiếu 'không mất chữ'.

    Không dùng so sánh từng byte vì việc cắt post làm mất khoảng trắng ở ranh
    giới (đúng về ngữ nghĩa: ranh giới post thay cho khoảng trắng).
    """
    return re.sub(r"\s+", "", text)


def _ends_mid_cluster(post: str) -> bool:
    if not post:
        return False
    if post[-1] in _DANGLING:
        return True
    clusters = iter_clusters(post)
    if not clusters:
        return True
    start, end = clusters[-1]
    cluster = post[start:end]
    # Một nửa của cặp regional indicator = lá cờ bị cắt đôi
    if len(cluster) == 1 and 0x1F1E6 <= ord(cluster) <= 0x1F1FF:
        return True
    return bool(is_emoji_cluster(cluster) and cluster.endswith("\u200d"))


def validate(
    posts: list[str],
    original: str,
    *,
    max_weight: int = 280,
    numbering: bool = True,
) -> None:
    """Ném SplitValidationError nếu vi phạm bất kỳ điều kiện nào."""
    if not posts:
        raise SplitValidationError("Không tạo được post nào từ nội dung này")

    for index, post in enumerate(posts, start=1):
        if not post or not post.strip():
            raise SplitValidationError(f"Post {index} rỗng")
        weight = weighted_length(post)
        if weight > max_weight:
            raise SplitValidationError(
                f"Post {index} dài {weight} ký tự trọng số, vượt {max_weight}"
            )
        if numbering:
            body = strip_suffix(post).strip()
            if not body:
                raise SplitValidationError(f"Post {index} chỉ gồm hậu tố đánh số")
        if _ends_mid_cluster(post):
            raise SplitValidationError(f"Post {index} kết thúc giữa một cụm emoji")

    bodies = [strip_suffix(p) if numbering else p for p in posts]
    if _compact("".join(bodies)) != _compact(original):
        raise SplitValidationError(
            "Nội dung sau khi chia không khớp bản gốc (mất hoặc thêm chữ)"
        )

    original_urls = find_urls(original)
    if original_urls:
        joined = "\n".join(posts)
        for start, end in original_urls:
            url = original[start:end]
            if url not in joined:
                raise SplitValidationError(f"URL bị cắt vụn: {url[:60]}...")

    # Không post nào được rỗng nghĩa (chỉ có dấu câu)
    for index, post in enumerate(posts, start=1):
        if not re.search(r"\w", post, flags=re.UNICODE):
            raise SplitValidationError(f"Post {index} không có nội dung chữ")
