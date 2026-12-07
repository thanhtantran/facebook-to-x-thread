"""Chi phí X API (pay-per-use).

Bảng giá chính thức: https://docs.x.com/x-api/getting-started/pricing
  Post: Create             $0.015 / request
  Post: Create (with URL)  $0.200 / request   <-- đắt gấp 13,3 lần
"""

from __future__ import annotations

from decimal import Decimal

from app.config import settings

POST_CREATE_USD = Decimal("0.015")
POST_CREATE_WITH_URL_USD = Decimal("0.200")


def estimate_cost(has_urls: list[bool]) -> Decimal:
    if settings.x_backend == "twitter_cli":
        return Decimal(0)
    total = Decimal(0)
    for has_url in has_urls:
        total += POST_CREATE_WITH_URL_USD if has_url else POST_CREATE_USD
    return total


def cost_breakdown(has_urls: list[bool]) -> dict[str, float | int]:
    plain = sum(1 for flag in has_urls if not flag)
    linked = sum(1 for flag in has_urls if flag)
    return {
        "plain_posts": plain,
        "linked_posts": linked,
        "total_usd": float(estimate_cost(has_urls)),
    }
