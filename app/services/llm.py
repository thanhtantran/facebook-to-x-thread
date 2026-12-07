"""Viết lại bài Facebook cho X bằng endpoint tương thích OpenAI.

MVP không nhúng SDK của nhà cung cấp nào: chỉ cần ``POST {base}/chat/completions``
với ``Authorization: Bearer``. Nhờ vậy cùng một cấu hình chạy được với OpenAI,
Groq, Together, OpenRouter, Ollama, LM Studio hay vLLM.

Nguyên tắc:

* Khoá API nằm trong database đã mã hoá (``Setting.llm_api``); module này chỉ nhận
  khoá đã giải mã từ tầng gọi.
* Không có cấu hình, không gọi mạng: trả lỗi rõ ràng thay vì đoán nội dung.
* Nội dung AI trả về được kiểm tra lại (không rỗng, không markdown thừa); phần
  chia thread vẫn do ``app.splitter`` quyết định để giữ đúng giới hạn ký tự.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass

import httpx
from sqlalchemy.orm import Session

from app import i18n
from app.config import (
    DEFAULT_LLM_MAX_TOKENS,
    DEFAULT_LLM_REASONING_EFFORT,
    REASONING_EFFORTS,
)
from app.config import (
    settings as app_settings,
)
from app.crypto import DecryptionError, get_cipher
from app.models import Setting

DEFAULT_TIMEOUT = 60.0
#: Giá trị dùng khi cả Cài đặt lẫn .env đều không khai báo.
DEFAULT_MAX_TOKENS = DEFAULT_LLM_MAX_TOKENS
DEFAULT_REASONING_EFFORT = DEFAULT_LLM_REASONING_EFFORT
#: Bài dài hơn mức này phải tóm tắt nhiều bước trước khi viết lại.
DIRECT_INPUT_CHARS = 8000
#: Trần tuyệt đối của một lần yêu cầu (khớp ``AIRefineRequest.content``).
MAX_INPUT_CHARS = 20000
#: Kích thước mỗi phần khi tóm tắt nhiều bước.
CHUNK_CHARS = 6000
#: Độ dài mục tiêu của bản tóm tắt mỗi phần.
SUMMARY_CHARS = 1200
#: Hai kiểu đầu ra: thread nhiều post, hoặc một post duy nhất.
MODES = ("thread", "single")

#: Chỉ dẫn cho model. Viết bằng tiếng Việt nhưng yêu cầu giữ nguyên ngôn ngữ bài gốc.
SYSTEM_PROMPT = (
    "Bạn là biên tập viên mạng xã hội, chuyển bài Facebook dài thành nội dung đăng X "
    "(Twitter) gọn và dễ đọc. Quy tắc bắt buộc:\n"
    "1. Giữ nguyên ngôn ngữ của bài gốc (bài tiếng Việt thì viết tiếng Việt, bài tiếng "
    "Anh thì viết tiếng Anh).\n"
    "2. Không bịa thêm số liệu, tên riêng, link hay trích dẫn không có trong bài.\n"
    "3. Giữ mọi link, mã giới thiệu và con số quan trọng; đặt link ở cuối đoạn liên quan.\n"
    "4. Không dùng markdown, không tiêu đề, không câu mở đầu kiểu “Dưới đây là…”.\n"
    "5. Câu đầu tiên phải đứng riêng và đủ hấp dẫn để người đọc dừng lại.\n"
    "6. Mỗi đoạn tối đa {limit} ký tự, cách nhau bằng một dòng trống, để hệ thống chia "
    "thành thread tự nhiên.\n"
    "7. Nếu bài quá dài, rút gọn còn khoảng một nửa nhưng không làm mất ý chính; giữ "
    "tối đa 3 hashtag.\n"
    '8. Trả về DUY NHẤT một JSON: {{"content": "toàn bộ nội dung đã viết lại"}}.'
)

_PROMPT_TAIL = "\n\nHãy viết lại theo đúng quy tắc đã nêu."
_USER_PREFIX = "Bài Facebook gốc:\n\n"

#: Dùng khi người dùng chọn "1 post": nén vào đúng một post X.
SYSTEM_PROMPT_SINGLE = (
    "Bạn là biên tập viên mạng xã hội, nén bài Facebook thành MỘT post X duy nhất. "
    "Quy tắc bắt buộc:\n"
    "1. Giữ nguyên ngôn ngữ của bài gốc.\n"
    "2. Không bịa thêm số liệu, tên riêng, link hay trích dẫn không có trong bài.\n"
    "3. Toàn bộ nội dung tối đa {limit} ký tự, tính cả link nếu có.\n"
    "4. Nêu ý chính và tối đa hai dữ kiện đắt giá nhất; bỏ ví dụ phụ và liệt kê dài.\n"
    "5. Không markdown, không tiêu đề, không câu mở đầu kiểu “Dưới đây là…”.\n"
    "6. Câu đầu phải đứng riêng và đủ hấp dẫn để người đọc dừng lại.\n"
    "7. Tối đa 2 hashtag.\n"
    '8. Trả về DUY NHẤT một JSON: {{"content": "nội dung đã viết lại"}}.'
)

#: Dùng cho từng phần khi bài gốc quá dài (map-reduce).
SUMMARY_PROMPT = (
    "Bạn đang tóm tắt một phần của bài Facebook dài để lát nữa viết lại cho X. "
    "Quy tắc bắt buộc:\n"
    "1. Giữ nguyên ngôn ngữ của phần này.\n"
    "2. Giữ mọi số liệu, tên riêng, mốc thời gian và LINK xuất hiện trong phần này.\n"
    "3. Không thêm thông tin ngoài phần đã cho, không bình luận.\n"
    "4. Viết cô đọng thành đoạn văn, tối đa {limit} ký tự, không markdown.\n"
    '5. Trả về DUY NHẤT một JSON: {{"content": "bản tóm tắt"}}.'
)
_SUMMARY_PREFIX = "Phần cần tóm tắt:\n\n"

_FENCE_RE = re.compile(r"^```[a-zA-Z]*\s*|\s*```$")
_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
_HEADING_RE = re.compile(r"^#{1,6}\s+", re.MULTILINE)


class LLMError(RuntimeError):
    """Lỗi gọi LLM, mang theo khoá dịch để tầng web hiển thị đúng ngôn ngữ."""

    def __init__(self, key: str, **params: object) -> None:
        self.key = key
        self.params = params
        super().__init__(i18n.translate("vi", key, **params))


@dataclass(frozen=True)
class LLMConfig:
    url: str
    model: str
    api_key: str = ""
    #: Số token tối đa cho một lần viết lại (xem Cài đặt hoặc LLM_MAX_TOKENS).
    max_tokens: int = DEFAULT_MAX_TOKENS
    #: minimal | low | medium | high (xem LLM_REASONING_EFFORT).
    reasoning_effort: str = DEFAULT_REASONING_EFFORT

    @property
    def ready(self) -> bool:
        return bool(self.url.strip() and self.model.strip())

    @property
    def effort(self) -> str:
        value = (self.reasoning_effort or "").strip().lower()
        return value if value in REASONING_EFFORTS else DEFAULT_REASONING_EFFORT

    @property
    def tokens(self) -> int:
        try:
            value = int(self.max_tokens)
        except (TypeError, ValueError):
            return DEFAULT_MAX_TOKENS
        return min(max(value, 16), 8192)


@dataclass(frozen=True)
class Refined:
    content: str
    model: str
    latency_ms: int
    #: Số lần gọi model; > 1 nghĩa là bài đã được tóm tắt nhiều bước.
    steps: int = 1


def chat_endpoint(value: str) -> str:
    """Chuẩn hoá URL người dùng nhập thành endpoint ``chat/completions``.

    ``https://api.openai.com`` → ``.../v1/chat/completions``
    ``https://api.openai.com/v1`` → ``.../v1/chat/completions``
    ``http://127.0.0.1:11434/v1/chat/completions`` → giữ nguyên
    """

    url = (value or "").strip().rstrip("/")
    if not url:
        raise LLMError("ai.err.incomplete")
    if not url.lower().startswith(("http://", "https://")):
        raise LLMError("ai.err.url")
    if url.endswith("/chat/completions"):
        return url
    if url.endswith("/v1"):
        return f"{url}/chat/completions"
    return f"{url}/v1/chat/completions"


def decrypt_key(row: Setting) -> str | None:
    """Giải mã ``llm_api``; trả None khi chưa đặt khoá."""

    if not row.llm_api:
        return None
    try:
        return get_cipher().decrypt(row.llm_api)
    except (DecryptionError, RuntimeError) as exc:
        raise LLMError("ai.err.key") from exc


def key_last4(row: Setting) -> str:
    """Bốn ký tự cuối để hiển thị “đã lưu”, không lộ khoá.

    Khoá có thể đến từ Cài đặt (đã mã hoá) hoặc từ ``LLM_API`` trong ``.env``.
    """

    try:
        plain = decrypt_key(row)
    except LLMError:
        return ""
    if not plain:
        plain = app_settings.llm_api
    if not plain:
        return ""
    return plain[-4:]


def config_from_row(row: Setting, *, require_enabled: bool = True) -> LLMConfig | None:
    """Dựng cấu hình từ bản ghi Settings; giá trị trống thì lấy nền từ ``.env``.

    Thứ tự ưu tiên: Cài đặt trong web → biến môi trường → mặc định trong code.
    Nhờ vậy cùng một cấu hình vừa sửa được trên UI vừa khai báo sẵn ở ``.env``
    cho máy mới, và không có hai nguồn sự thật chồng chéo.
    """

    if require_enabled and not row.ai_enabled:
        return None
    url = (row.llm_url or "").strip() or app_settings.llm_url
    model = (row.llm_model or "").strip() or app_settings.llm_model
    if not url or not model:
        return None
    api_key = decrypt_key(row) or app_settings.llm_api
    max_tokens = row.llm_max_tokens or app_settings.llm_max_tokens
    effort = row.llm_reasoning_effort or app_settings.llm_reasoning_effort
    return LLMConfig(
        url=url,
        model=model,
        api_key=api_key or "",
        max_tokens=max_tokens,
        reasoning_effort=effort,
    )


def load_config(session: Session, *, require_enabled: bool = True) -> LLMConfig:
    row = session.get(Setting, 1)
    if row is None:
        raise LLMError("ai.err.no_config")
    config = config_from_row(row, require_enabled=require_enabled)
    if config is None:
        raise LLMError("ai.err.no_config")
    return config


def _headers(config: LLMConfig) -> dict[str, str]:
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if config.api_key:
        headers["Authorization"] = f"Bearer {config.api_key}"
    return headers


def _error_detail(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return response.text[:300].strip()
    if isinstance(body, dict):
        error = body.get("error")
        if isinstance(error, dict):
            return str(error.get("message") or "").strip()
        if error:
            return str(error).strip()
        return str(body.get("message") or "").strip()
    return ""


def _adjust_for_unsupported(body: dict, detail: str, status: int) -> dict | None:
    """Bỏ/đổi tham số mà model không nhận, để không chết vì 400.

    Mỗi nhà cung cấp từ chối một kiểu: model reasoning của OpenAI không nhận
    ``temperature`` và đòi ``max_completion_tokens``; một số máy chủ nội bộ lại
    không biết ``reasoning_effort``. Gặp 400 có nhắc tên tham số thì gỡ đúng tham
    số đó rồi thử lại (tối đa vài lần), thay vì bắt người dùng đổi cấu hình.
    """

    if status != 400 or not detail:
        return None
    lowered = detail.lower()
    if "max_completion_tokens" in lowered and "max_tokens" in body:
        adjusted = dict(body)
        adjusted["max_completion_tokens"] = adjusted.pop("max_tokens")
        return adjusted
    for parameter in ("reasoning_effort", "temperature", "max_tokens"):
        if parameter in body and parameter in lowered:
            adjusted = dict(body)
            adjusted.pop(parameter, None)
            return adjusted
    return None


def _post(
    config: LLMConfig,
    payload: dict,
    *,
    timeout: float,
    client: httpx.Client | None = None,
) -> dict:
    endpoint = chat_endpoint(config.url)
    owned = client is None
    http = client or httpx.Client(timeout=httpx.Timeout(timeout))
    body = dict(payload)
    status = 0
    detail = ""
    try:
        for _ in range(3):
            try:
                response = http.post(endpoint, json=body, headers=_headers(config))
            except httpx.TimeoutException as exc:
                raise LLMError("ai.err.timeout") from exc
            except httpx.HTTPError as exc:
                raise LLMError("ai.err.unreachable") from exc

            status = response.status_code
            if status < 400:
                break
            detail = _error_detail(response)
            adjusted = _adjust_for_unsupported(body, detail, status)
            if adjusted is None:
                raise LLMError("ai.err.http", status=status, detail=detail)
            body = adjusted
        else:
            raise LLMError("ai.err.http", status=status, detail=detail)
    finally:
        if owned:
            http.close()

    try:
        data = response.json()
    except ValueError as exc:
        raise LLMError("ai.err.bad_format") from exc
    if not isinstance(data, dict):
        raise LLMError("ai.err.bad_format")
    return data


def _finish_reason(data: dict) -> str:
    choices = data.get("choices")
    if isinstance(choices, list) and choices and isinstance(choices[0], dict):
        return str(choices[0].get("finish_reason") or "")
    return ""


def _message_text(data: dict, *, allow_empty: bool = False) -> str:
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        raise LLMError("ai.err.bad_format")
    first = choices[0] if isinstance(choices[0], dict) else {}
    message = first.get("message")
    if isinstance(message, dict):
        content = message.get("content")
        if isinstance(content, str) and (content.strip() or allow_empty):
            return content
    text = first.get("text")
    if isinstance(text, str) and (text.strip() or allow_empty):
        return text
    if allow_empty and first:
        # Model reasoning có thể trả content rỗng nhưng phản hồi vẫn hợp lệ.
        return ""
    raise LLMError("ai.err.bad_format")


def _first_json_object(value: str) -> str | None:
    """Lấy khối ``{...}`` cân bằng đầu tiên khi model thêm lời dẫn quanh JSON."""

    start = value.find("{")
    if start < 0:
        return None
    depth = 0
    in_string = False
    escape = False
    for index in range(start, len(value)):
        char = value[index]
        if in_string:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return value[start : index + 1]
    return None


def extract_content(raw: str) -> str:
    """Bóc phần nội dung khỏi phản hồi của model."""

    cleaned = _FENCE_RE.sub("", (raw or "").strip()).strip()
    if not cleaned:
        raise LLMError("ai.err.empty")

    candidates = [cleaned]
    maybe = _first_json_object(cleaned)
    if maybe and maybe != cleaned:
        candidates.append(maybe)

    for candidate in candidates:
        try:
            data = json.loads(candidate)
        except ValueError:
            continue
        if isinstance(data, dict):
            for key in ("content", "text", "output", "result", "post"):
                value = data.get(key)
                if isinstance(value, str) and value.strip():
                    return _tidy(value)
            posts = data.get("posts") or data.get("thread")
            if isinstance(posts, list):
                joined = "\n\n".join(str(item).strip() for item in posts if str(item).strip())
                if joined:
                    return _tidy(joined)

    if cleaned.startswith("{"):
        raise LLMError("ai.err.bad_format")
    return _tidy(cleaned)


def _tidy(value: str) -> str:
    text = value.replace("\r\n", "\n").replace("\r", "\n")
    text = _BOLD_RE.sub(r"\1", text)
    text = _HEADING_RE.sub("", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = "\n".join(line.rstrip() for line in text.split("\n")).strip()
    if not text:
        raise LLMError("ai.err.empty")
    return text


def _payload(config: LLMConfig, messages: list[dict], *, max_tokens: int | None = None) -> dict:
    """Payload theo đúng định dạng OpenAI; không gửi ``temperature``."""

    return {
        "model": config.model,
        "messages": messages,
        "max_tokens": max_tokens or config.tokens,
        "reasoning_effort": config.effort,
        "stream": False,
    }


def _chunk(text: str, size: int) -> list[str]:
    """Cắt thành các phần ~``size`` ký tự, ưu tiên ranh giới đoạn/câu."""

    chunks: list[str] = []
    remaining = text
    while len(remaining) > size:
        cut = remaining.rfind("\n\n", 0, size)
        if cut < size // 2:
            cut = remaining.rfind("\n", 0, size)
        if cut < size // 2:
            cut = remaining.rfind(". ", 0, size)
            cut = cut + 1 if cut >= 0 else cut
        if cut < size // 2:
            cut = size
        piece = remaining[:cut].strip()
        if piece:
            chunks.append(piece)
        remaining = remaining[cut:].lstrip()
    if remaining.strip():
        chunks.append(remaining.strip())
    return chunks


def _summarise(
    chunk: str,
    config: LLMConfig,
    *,
    timeout: float,
    client: httpx.Client | None,
) -> str:
    """Tóm tắt một phần; ngân sách token riêng vì bản tóm tắt dài hơn một post X."""

    budget = min(max(config.tokens, 1024), 4096)
    messages = [
        {"role": "system", "content": SUMMARY_PROMPT.format(limit=SUMMARY_CHARS)},
        {"role": "user", "content": _SUMMARY_PREFIX + chunk},
    ]
    data = _post(
        config,
        _payload(config, messages, max_tokens=budget),
        timeout=timeout,
        client=client,
    )
    if _finish_reason(data) == "length":
        raise LLMError("ai.err.truncated", n=budget)
    return extract_content(_message_text(data))


def _condense(
    source: str,
    config: LLMConfig,
    *,
    timeout: float,
    client: httpx.Client | None,
) -> tuple[str, int]:
    """Tóm tắt kiểu map-reduce cho bài dài hơn ``DIRECT_INPUT_CHARS``.

    Bài dài được cắt thành từng phần, tóm tắt riêng (giữ số liệu và link), rồi ghép
    lại — nhờ vậy không phần nào bị cắt cụt vì giới hạn đầu vào. Tối đa hai vòng để
    không bao giờ gọi model vô hạn lần.
    """

    calls = 0
    current = source
    for _round in range(2):
        if len(current) <= DIRECT_INPUT_CHARS:
            break
        parts = _chunk(current, CHUNK_CHARS)
        summaries = []
        for part in parts:
            summaries.append(_summarise(part, config, timeout=timeout, client=client))
            calls += 1
        current = "\n\n".join(s for s in summaries if s)
    return current, calls + 1


def refine(
    text: str,
    config: LLMConfig,
    *,
    max_characters: int = 280,
    language: str = "vi",
    mode: str = "thread",
    timeout: float = DEFAULT_TIMEOUT,
    client: httpx.Client | None = None,
) -> Refined:
    """Gọi LLM để viết lại ``text`` cho phù hợp với X."""

    source = (text or "").strip()
    if not source:
        raise LLMError("ai.err.empty")
    if len(source) > MAX_INPUT_CHARS:
        raise LLMError("ai.err.too_long", n=len(source), limit=MAX_INPUT_CHARS)
    if mode not in MODES:
        raise LLMError("ai.err.mode", value=mode)
    if not config.ready:
        raise LLMError("ai.err.incomplete")

    limit = max(120, min(int(max_characters or 280), 4000))
    steps = 1
    if len(source) > DIRECT_INPUT_CHARS:
        source, steps = _condense(source, config, timeout=timeout, client=client)
        if len(source) > MAX_INPUT_CHARS:
            raise LLMError("ai.err.too_long", n=len(source), limit=MAX_INPUT_CHARS)

    keep_language = i18n.normalise_lang(language) == "en"
    hint = "Keep the source language" if keep_language else "Giữ nguyên ngôn ngữ bài gốc"
    template = SYSTEM_PROMPT_SINGLE if mode == "single" else SYSTEM_PROMPT
    messages = [
        {"role": "system", "content": template.format(limit=limit) + f"\n9. {hint}."},
        {"role": "user", "content": _USER_PREFIX + source + _PROMPT_TAIL},
    ]
    started = time.monotonic()
    data = _post(config, _payload(config, messages), timeout=timeout, client=client)
    elapsed = int((time.monotonic() - started) * 1000)
    if _finish_reason(data) == "length":
        # Cắt giữa JSON sẽ thành lỗi “sai định dạng” rất khó hiểu, nên báo đúng nguyên nhân.
        raise LLMError("ai.err.truncated", n=config.tokens)
    content = extract_content(_message_text(data))
    model = str(data.get("model") or config.model)
    return Refined(content=content, model=model, latency_ms=elapsed, steps=steps)


def check(
    config: LLMConfig, *, timeout: float = 20.0, client: httpx.Client | None = None
) -> Refined:
    """Gửi một prompt rất ngắn để xác nhận URL/khoá/model dùng được."""

    payload = _payload(
        config, [{"role": "user", "content": "ping"}], max_tokens=min(config.tokens, 16)
    )
    started = time.monotonic()
    data = _post(config, payload, timeout=timeout, client=client)
    elapsed = int((time.monotonic() - started) * 1000)
    return Refined(
        content=_message_text(data, allow_empty=True).strip(),
        model=str(data.get("model") or config.model),
        latency_ms=elapsed,
    )
