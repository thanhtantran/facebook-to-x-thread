"""Chẩn đoán việc lấy nội dung bài Facebook trên máy đang chạy.

Dùng khi bấm “Lấy nội dung” bị lỗi, đặc biệt trên Orange Pi:

    .venv/bin/python -m scripts.probe_facebook "https://www.facebook.com/.../posts/..."

Script in ra từng đường (noscript, embed, mbasic, www): mã HTTP, số byte, có khớp
khung bài viết hay không, lấy được qua HTML hay JSON bootstrap, độ dài và đoạn đầu
của nội dung. Không in cookie/token.
"""

from __future__ import annotations

import sys

import httpx

from app.sources import facebook_fetch as fb


def _preview(text: str, limit: int = 160) -> str:
    flat = " ".join(text.split())
    return flat[:limit] + ("…" if len(flat) > limit else "")


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2

    try:
        ref = fb.parse_facebook_url(argv[1])
    except ValueError as exc:
        print(f"URL không hợp lệ: {exc}")
        return 2

    print(f"URL chuẩn hoá : {ref.canonical_url}")
    print(f"Loại bài      : {ref.kind} | hỗ trợ: {ref.supported}")
    if ref.kind in {"group", "video"} or not ref.supported:
        print(f"Kết luận      : không lấy tự động — {ref.note}")
        return 1

    client = httpx.Client(
        timeout=httpx.Timeout(fb.DEFAULT_TIMEOUT),
        headers=fb._HEADERS,
        follow_redirects=False,
    )
    print(f"User-Agent    : {fb._USER_AGENT}")

    matched = 0
    try:
        for method, url in fb._targets(ref.canonical_url):
            try:
                status, html = fb._get_html(client, url)
            except fb.SourceFetchError as exc:
                print(f"- {method:18} LỖI  {exc}")
                continue
            except httpx.HTTPError as exc:
                print(f"- {method:18} LỖI  {type(exc).__name__}: {exc}")
                continue

            found = fb.extract_post_text(html)
            blocked = fb._is_blocked_page(html)
            print(
                f"- {method:18} HTTP {status} | {len(html):>7} ký tự | "
                f"khớp={bool(found)} | tường đăng nhập={blocked}"
            )
            if found is not None:
                matched += 1
                print(
                    f"    nguồn={found.via} | dài={len(found.text)} | "
                    f"rút gọn={found.truncated}"
                )
                print(f"    đầu: {_preview(found.text)}")
    finally:
        client.close()

    print(f"Kết luận      : {matched} đường trả về nội dung")
    return 0 if matched else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
