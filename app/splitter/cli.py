"""Tiện ích chia thread từ dòng lệnh.

    python -m app.splitter.cli --file bai.txt
    python -m app.splitter.cli --text "Xin chào..." --no-numbering
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.splitter.service import SplitError, build_plan


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Chia bài viết thành thread cho X")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--file", type=Path, help="Đường dẫn file .txt (UTF-8)")
    source.add_argument("--text", help="Nội dung trực tiếp")
    parser.add_argument("--max", type=int, default=280, help="Giới hạn ký tự trọng số")
    parser.add_argument("--no-numbering", action="store_true", help="Không đánh số i/n")
    parser.add_argument(
        "--link-policy",
        default="keep",
        choices=["keep", "strip_params"],
        help="Xử lý tham số tracking trong URL",
    )
    args = parser.parse_args(argv)

    text = args.file.read_text(encoding="utf-8") if args.file else args.text
    try:
        plan = build_plan(
            text,
            max_weight=args.max,
            numbering=not args.no_numbering,
            link_policy=args.link_policy,
        )
    except SplitError as exc:
        print(f"LỖI: {exc}", file=sys.stderr)
        return 1

    for warning in plan.warnings:
        print(f"! {warning}")
    print(
        f"\n{plan.total_posts} post | chi phí ước tính ${float(plan.estimated_cost_usd):.3f}\n"
    )
    for index, (post, weight) in enumerate(
        zip(plan.posts, plan.weights, strict=True), start=1
    ):
        print(f"--- post {index} ({weight}/{args.max}) ---")
        print(post)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
