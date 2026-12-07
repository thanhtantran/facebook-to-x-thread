"""Chia nội dung thành các post, ưu tiên ranh giới ngữ nghĩa.

Thứ tự ưu tiên (spec §5.3):
  1. hết câu (. ! ?)
  2. ranh giới đoạn (\n\n)
  3. dấu câu ngữ nghĩa (; : — – ,)
  4. khoảng trắng giữa từ
  5. cắt giữa từ — chỉ khi từ dài hơn cả ngân sách
"""

from __future__ import annotations

from app.splitter.counter import (
    atomic_spans,
    iter_clusters,
    weighted_length,
)
from app.splitter.tokenizer import (
    split_clauses,
    split_paragraphs,
    split_sentences,
    split_words,
)


def hard_split(text: str, budget: int) -> list[str]:
    """Cắt cứng theo cụm hiển thị, không bao giờ cắt giữa URL/emoji/handle."""
    if not text:
        return []
    spans = {start: end for start, end in atomic_spans(text)}
    clusters = iter_clusters(text)
    out: list[str] = []
    current = ""
    current_weight = 0
    index = 0
    while index < len(clusters):
        start, end = clusters[index]
        if start in spans:
            atom_end = spans[start]
            next_index = index
            # Lấy luôn mọi cluster nằm trong span nguyên tử
            while next_index < len(clusters) and clusters[next_index][1] <= atom_end:
                next_index += 1
            piece = text[start:atom_end]
            step = max(next_index, index + 1)
        else:
            piece = text[start:end]
            step = index + 1
        weight = weighted_length(piece)
        if current and current_weight + weight > budget:
            out.append(current)
            current = piece
            current_weight = weight
        else:
            current += piece
            current_weight += weight
        index = step
    if current:
        out.append(current)
    return out


def fit_block(text: str, budget: int) -> list[str]:
    """Chia một khối quá dài thành các mảnh vừa ngân sách (đệ quy theo ưu tiên)."""
    if not text:
        return []
    if weighted_length(text) <= budget:
        return [text]
    for splitter in (split_clauses, split_words):
        parts = splitter(text)
        if len(parts) > 1:
            return pack(parts, budget, allow_fit=True)
    return hard_split(text, budget)


def pack(items: list[str], budget: int, *, allow_fit: bool = True) -> list[str]:
    """Gom các mảnh theo thứ tự vào từng post, không vượt ngân sách."""
    posts: list[str] = []
    current = ""
    current_weight = 0
    for item in items:
        weight = weighted_length(item)
        if current and current_weight + weight > budget:
            posts.append(current)
            current = ""
            current_weight = 0
        if not current and weight > budget:
            if not allow_fit:
                raise ValueError("Khối vượt ngân sách nhưng không được chia nhỏ")
            chunks = fit_block(item, budget)
            posts.extend(chunks[:-1])
            current = chunks[-1] if chunks else ""
            current_weight = weighted_length(current)
            continue
        current += item
        current_weight += weight
    if current:
        posts.append(current)
    return posts


def segment(text: str, budget: int) -> list[str]:
    """Chia toàn bộ văn bản (đã normalize) thành các post thô, chưa đánh số."""
    if budget <= 0:
        raise ValueError("Ngân sách ký tự phải lớn hơn 0")
    if not text.strip():
        return []
    posts: list[str] = []
    current = ""
    for paragraph in split_paragraphs(text):
        for sentence in split_sentences(paragraph):
            weight = weighted_length(sentence)
            if current and weighted_length(current) + weight > budget:
                if current.strip():
                    posts.append(current)
                current = ""
            if weight > budget and not current:
                chunks = fit_block(sentence, budget)
                posts.extend(chunks[:-1])
                current = chunks[-1] if chunks else ""
            else:
                current += sentence
    if current.strip():
        posts.append(current)
    return [post.strip() for post in posts if post.strip()]
