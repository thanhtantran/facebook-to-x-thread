"""Đánh số thread mà không bao giờ làm post vượt giới hạn.

Vì sao phải "đặt trước" ngân sách hậu tố: hậu tố ` 1/9` dài 4 ký tự nhưng
` 10/12` dài 6. Nếu chia trước rồi mới ghép số, khi số post vượt 9 sẽ có post
vượt 280 → phải chia lại → tổng số post đổi → hậu tố đổi → có thể lặp vô hạn.
Cách ở đây: chừa sẵn 8 ký tự (đủ cho ` 999/999`), chia với ngân sách còn lại,
rồi ghép hậu tố thật. Luôn hội tụ sau một vòng và kết quả tất định.
"""

from __future__ import annotations

from app.splitter.counter import weighted_length
from app.splitter.segmenter import segment

#: " 999/999" = 8 ký tự. Thread v1 không thể dài hơn 999 post.
SUFFIX_RESERVE = 8
MAX_THREAD_POSTS = 999


class NumberingError(ValueError):
    """Không thể đánh số thread (quá dài hoặc ngân sách không đủ)."""


def suffix_for(index: int, total: int, fmt: str = "{i}/{n}") -> str:
    return fmt.format(i=index, n=total)


def strip_suffix(post: str) -> str:
    """Bỏ hậu tố đánh số ở cuối post (nếu có)."""
    if "/" not in post:
        return post
    head, _, tail = post.rpartition(" ")
    if head and tail and tail.replace("/", "").isdigit():
        return head
    return post


def split_with_numbering(
    text: str,
    *,
    max_weight: int = 280,
    numbering: bool = True,
    fmt: str = "{i}/{n}",
) -> list[str]:
    if max_weight <= SUFFIX_RESERVE:
        raise NumberingError(
            f"Giới hạn {max_weight} quá nhỏ để vừa nội dung vừa hậu tố đánh số"
        )
    if not numbering:
        posts = segment(text, max_weight)
        return posts

    budget = max_weight - SUFFIX_RESERVE
    posts = segment(text, budget)
    if len(posts) > MAX_THREAD_POSTS:
        raise NumberingError(
            f"Nội dung cần {len(posts)} post, vượt giới hạn {MAX_THREAD_POSTS} của v1"
        )
    total = len(posts)
    numbered = [f"{post} {suffix_for(i, total, fmt)}" for i, post in enumerate(posts, start=1)]

    # Phòng thủ: nếu vì lý do nào đó vẫn vượt, siết ngân sách rồi chia lại.
    tighten = 1
    while any(weighted_length(p) > max_weight for p in numbered) and tighten <= 3:
        budget = max_weight - SUFFIX_RESERVE - tighten
        posts = segment(text, budget)
        total = len(posts)
        numbered = [
            f"{post} {suffix_for(i, total, fmt)}" for i, post in enumerate(posts, start=1)
        ]
        tighten += 1
    return numbered
