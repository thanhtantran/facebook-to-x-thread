"""Tách câu/đoạn/mệnh đề, giữ nguyên từng ký tự gốc.

Mọi hàm ở đây trả về các mảnh mà khi ghép lại (không thêm gì) thì bằng đúng
chuỗi đầu vào. Nhờ vậy segmenter có thể ưu tiên ranh giới câu mà không làm mất
chữ, và validator kiểm tra được điều đó.
"""

from __future__ import annotations

import re

from app.splitter.counter import atomic_spans

#: Viết tắt hay gặp trong văn bản Việt/Anh — không cắt câu ngay sau chúng.
ABBREVIATIONS: frozenset[str] = frozenset(
    {
        "v.v.",
        "v.v",
        "vv.",
        "tp.",
        "tp",
        "q.",
        "p.",
        "pgs.",
        "gs.",
        "ts.",
        "ths.",
        "bs.",
        "ks.",
        "mr.",
        "mrs.",
        "ms.",
        "dr.",
        "prof.",
        "st.",
        "e.g.",
        "i.e.",
        "etc.",
        "vs.",
        "no.",
        "sđt.",
        "đt.",
    }
)

_PARAGRAPH_SEP_RE = re.compile(r"\n{2,}")
_SENTENCE_END_RE = re.compile(r"[.!?…]+[\"'”’)\]»]*")
_CLAUSE_END_RE = re.compile(r"[;:—–]|,(?=\s)")


def split_paragraphs(text: str) -> list[str]:
    """Chia theo dòng trống; dấu phân cách được gắn vào cuối đoạn trước."""
    out: list[str] = []
    cursor = 0
    for match in _PARAGRAPH_SEP_RE.finditer(text):
        chunk = text[cursor : match.end()]
        if chunk.strip():
            out.append(chunk)
        elif out:
            out[-1] += chunk
        cursor = match.end()
    tail = text[cursor:]
    if tail.strip():
        out.append(tail)
    elif tail and out:
        out[-1] += tail
    return out or ([text] if text else [])


def _token_before(text: str, position: int) -> str:
    start = position
    while start > 0 and not text[start - 1].isspace():
        start -= 1
    return text[start:position].lower()


def split_sentences(paragraph: str) -> list[str]:
    """Cắt sau . ! ? … khi theo sau là khoảng trắng, có né viết tắt."""
    if not paragraph:
        return []
    pieces: list[str] = []
    cursor = 0
    for match in _SENTENCE_END_RE.finditer(paragraph):
        end = match.end()
        following = paragraph[end:end + 1]
        if following and not following.isspace():
            continue  # "3.5", "TP.HCM", "example.com"
        token = _token_before(paragraph, match.start() + 1)
        if token in ABBREVIATIONS:
            continue
        # Nuốt luôn khoảng trắng ngay sau dấu câu
        while end < len(paragraph) and paragraph[end] in " \t":
            end += 1
        chunk = paragraph[cursor:end]
        if chunk.strip():
            pieces.append(chunk)
            cursor = end
    leftover = paragraph[cursor:]
    if leftover.strip():
        pieces.append(leftover)
    elif leftover and pieces:
        pieces[-1] += leftover
    return pieces


def split_clauses(sentence: str) -> list[str]:
    """Cắt mềm tại ; : — – và dấu phẩy, nhưng KHÔNG cắt trong URL/email/handle.

    Bắt buộc có khoảng trắng sau dấu câu: nếu không, `https://...` sẽ bị cắt
    ngay sau `https:` và URL vỡ thành hai post.
    """
    if not sentence:
        return []
    spans = atomic_spans(sentence)
    pieces: list[str] = []
    cursor = 0
    for match in _CLAUSE_END_RE.finditer(sentence):
        end = match.end()
        if end < len(sentence) and not sentence[end].isspace():
            continue
        if any(start < end < stop for start, stop in spans):
            continue
        chunk = sentence[cursor:end]
        if chunk.strip():
            pieces.append(chunk)
            cursor = end
    leftover = sentence[cursor:]
    if leftover:
        if leftover.strip() or not pieces:
            pieces.append(leftover)
        else:
            pieces[-1] += leftover
    return pieces


def split_words(text: str) -> list[str]:
    """Cắt tại khoảng trắng, giữ khoảng trắng ở cuối mảnh trước."""
    if not text:
        return []
    parts = re.split(r"(\s+)", text)
    merged: list[str] = []
    for part in parts:
        if not part:
            continue
        if part.isspace() and merged:
            merged[-1] += part
        else:
            merged.append(part)
    return merged or [text]
