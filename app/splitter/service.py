"""Ghép toàn bộ pipeline chia thread: normalize → segment → numbering → validate."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from app import i18n
from app.pricing import estimate_cost
from app.splitter import normalizer
from app.splitter.counter import count_urls, find_urls, weighted_length
from app.splitter.numbering import (
    MAX_THREAD_POSTS,
    SUFFIX_RESERVE,
    NumberingError,
    split_with_numbering,
    suffix_for,
)
from app.splitter.segmenter import segment
from app.splitter.validator import SplitValidationError, validate

#: Chính sách link hợp lệ. ``first_post`` = dồn mọi link về post đầu thread,
#: vì X từ chối (hoặc tính phí riêng cho) reply có link.
LINK_POLICIES = ("keep", "strip_params", "first_post")


class SplitError(ValueError):
    """Không thể tạo thread từ nội dung này."""


@dataclass(frozen=True)
class ThreadPlan:
    original: str
    normalized: str
    posts: list[str]
    weights: list[int]
    url_counts: list[int]
    estimated_cost_usd: Decimal
    warnings: list[str] = field(default_factory=list)

    @property
    def total_posts(self) -> int:
        return len(self.posts)

    def as_dict(self) -> dict:
        return {
            "original": self.original,
            "normalized": self.normalized,
            "posts": [
                {
                    "index": index,
                    "text": post,
                    "weight": weight,
                    "url_count": urls,
                    "has_url": urls > 0,
                }
                for index, (post, weight, urls) in enumerate(
                    zip(self.posts, self.weights, self.url_counts, strict=True), start=1
                )
            ],
            "total_posts": len(self.posts),
            "estimated_cost_usd": float(self.estimated_cost_usd),
            "warnings": self.warnings,
        }


def _relocate_links(
    text: str, *, max_weight: int, numbering: bool
) -> tuple[list[str], str]:
    """Chuyển mọi URL về cuối post đầu, chia phần còn lại thành thread.

    Post đầu được cấp ít ngân sách hơn đúng bằng độ dài khối link, nên không bao
    giờ vượt giới hạn; các post sau sạch link để X không từ chối khi đăng.

    Trả về (danh sách post đã đánh số, văn bản tham chiếu để kiểm tra không mất chữ).
    """

    spans = find_urls(text)
    if not spans:
        return (
            split_with_numbering(text, max_weight=max_weight, numbering=numbering),
            text,
        )

    urls: list[str] = []
    pieces: list[str] = []
    cursor = 0
    for start, end in spans:
        url = text[start:end]
        if url not in urls:
            urls.append(url)
        pieces.append(text[cursor:start])
        cursor = end
    pieces.append(text[cursor:])

    body = normalizer.normalize("".join(pieces))
    block = "\n" + "\n".join(urls)
    reserve = SUFFIX_RESERVE if numbering else 0
    first_budget = max_weight - reserve - weighted_length(block)
    if first_budget < 40:
        raise SplitError(
            f"Khối link dài {weighted_length(block)} ký tự, không còn chỗ cho post đầu "
            f"trong giới hạn {max_weight}"
        )

    # Post đầu chỉ dùng first_budget; phần còn lại chia với ngân sách thường.
    head, *rest = segment(body, first_budget) or [""]
    remainder = "\n\n".join(rest)
    tail = segment(remainder, max_weight - reserve) if remainder else []
    bodies = [item for item in [head, *tail] if item.strip()]

    if bodies:
        posts = [bodies[0].rstrip() + block, *bodies[1:]]
        reference = normalizer.normalize(
            bodies[0].rstrip() + block + "\n\n" + "\n\n".join(bodies[1:])
        )
    else:
        # Không còn chữ nào ngoài link: post đầu chỉ gồm danh sách link.
        posts = ["\n".join(urls)]
        reference = normalizer.normalize("\n".join(urls))

    if len(posts) > MAX_THREAD_POSTS:
        raise NumberingError(
            f"Nội dung cần {len(posts)} post, vượt giới hạn {MAX_THREAD_POSTS} của v1"
        )
    if numbering:
        total = len(posts)
        posts = [
            f"{post} {suffix_for(index, total)}"
            for index, post in enumerate(posts, start=1)
        ]
    return posts, reference


def build_plan(
    text: str,
    *,
    max_weight: int = 280,
    numbering: bool = True,
    link_policy: str = "keep",
    cost_warn_usd: float = 0.50,
    lang: str = "vi",
) -> ThreadPlan:
    def _(key: str, **params: object) -> str:
        return i18n.translate(lang, key, **params)

    original = text or ""
    normalized = normalizer.normalize(original)
    if not normalized:
        raise SplitError(_("split.error.empty"))

    if link_policy in {"strip_params", "first_post"}:
        # Cả hai chính sách đều không muốn mang utm_/fbclid sang X.
        normalized = normalizer.normalize(normalizer.strip_tracking_params(normalized))
    if link_policy not in LINK_POLICIES:
        raise SplitError(_("split.error.link_policy", value=link_policy))

    try:
        if link_policy == "first_post":
            posts, reference = _relocate_links(
                normalized, max_weight=max_weight, numbering=numbering
            )
        else:
            posts, reference = (
                split_with_numbering(
                    normalized, max_weight=max_weight, numbering=numbering
                ),
                normalized,
            )
        validate(posts, reference, max_weight=max_weight, numbering=numbering)
    except (ValueError, SplitValidationError) as exc:
        raise SplitError(str(exc)) from exc

    weights = [weighted_length(post) for post in posts]
    url_counts = [count_urls(post) for post in posts]
    cost = estimate_cost([count > 0 for count in url_counts])

    warnings: list[str] = []
    linked = sum(1 for count in url_counts if count)
    if link_policy == "first_post" and linked:
        warnings.append(
            _("split.warn.links_first_post", n=sum(url_counts))
        )
    if linked:
        warnings.append(_("split.warn.links", n=linked))
    if float(cost) >= cost_warn_usd:
        warnings.append(
            _("split.warn.cost", cost=f"{float(cost):.3f}", limit=f"{cost_warn_usd:.2f}")
        )
    if len(posts) >= 25:
        warnings.append(_("split.warn.too_long", n=len(posts)))

    return ThreadPlan(
        original=original,
        normalized=normalized,
        posts=posts,
        weights=weights,
        url_counts=url_counts,
        estimated_cost_usd=cost,
        warnings=warnings,
    )
