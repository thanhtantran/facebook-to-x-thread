# Kế hoạch triển khai — Facebook-to-X Thread Publisher v1

**Nguồn:** `facebook-to-x-thread-publisher-design.md` (Technical Design Spec v1.0, 12/2026)
**Ngày lập kế hoạch:** 04/12/2026
**Giả định nguồn lực:** 1 lập trình viên full-time, quen Python/FastAPI
**Ước lượng tổng:** 22–26 ngày công (~5 tuần), chia 7 giai đoạn có cổng kiểm soát

---

## 0. Kết luận trước khi đọc chi tiết

Spec đủ chặt để bắt tay làm, nhưng có **3 điểm phải chốt trước khi viết dòng code đầu tiên**, vì chúng quyết định kiến trúc chứ không phải chi tiết thi công:

| # | Vấn đề | Ảnh hưởng | Đề xuất |
|---|---|---|---|
| 1 | **Lấy nội dung Facebook** không phải "một module", mà là giới hạn pháp lý + quyền truy cập | Có thể mất 1–3 tuần chờ App Review mà kết quả vẫn là "không đọc được bài cá nhân" | Đảo ưu tiên: **dán tay là đường chính**, Graph API là đường phụ. Xem §2.1 |
| 2 | **Chi phí X API**: post chứa link giá **$0.20**, gấp 13,3 lần post thường ($0.015) | Một thread 5 post có 1 link = **$0.26**, không phải $0.075 như bảng ở spec §13.1 | Thêm bộ đếm chi phí + chính sách xử lý link trước khi publish. Xem §2.2 |
| 3 | **Đếm ký tự X**: dùng package `twitter_text` (`parse_tweet`) thay vì tự viết | Nếu tự viết sai, publish sẽ bị X trả 400 hoặc cắt cụt nội dung | Dùng thư viện + bộ test vector đối chiếu. Xem §2.3 |

Nếu chỉ cần dùng ngay cho bản thân, có **phương án B — MVP 1 tuần** (§6): dán tay → split → publish → lịch sử, bỏ Facebook fetcher và AI. Nên làm B trước rồi mở rộng, vì 80% giá trị nằm ở splitter + publisher, còn 80% rủi ro nằm ở Facebook.

---

## 1. Phạm vi

### 1.1 Làm trong v1

- Nhập URL bài Facebook → lấy nội dung (theo khả năng được phép) hoặc dán tay.
- Chuẩn hoá văn bản, giữ nguyên tiếng Việt có dấu, emoji, xuống dòng, URL.
- Chia thành thread theo giới hạn **280 ký tự có trọng số**, ưu tiên ranh giới câu/đoạn.
- Đánh số `i/n` nằm trong giới hạn.
- Đăng tuần tự lên X, mỗi post trả lời post trước.
- Chịu lỗi giữa chừng: không đăng trùng, resume đúng post kế tiếp.
- Dashboard 5 màn hình, lịch sử, SSE tiến độ.
- AI tuỳ chọn, **mặc định TẮT**, có kiểm định đầu ra.
- Đóng gói Docker Compose.

### 1.2 Không làm trong v1 (ghi rõ để tránh trôi phạm vi)

- Đăng lên platform khác (chỉ thiết kế adapter, không implement).
- Video/album ảnh từ Facebook (`fb.watch`, `/photos/`) — chỉ nhận diện URL rồi báo "ngoài phạm vi".
- Nhiều người dùng, nhiều tài khoản X, multi-tenant.
- Lên lịch đăng (scheduling), hàng đợi phân tán (Redis/Celery/K8s).
- Crawl hàng loạt / batch nhiều URL.
- Kéo comment, reaction, bài liên quan.

---

## 2. Ba điều chỉnh so với spec (có căn cứ)

### 2.1 Facebook fetcher: hạ xuống đường phụ, dán tay lên đường chính

Spec §3.2 và §19.1 đã cảnh báo đúng, nhưng vẫn xếp Fetcher là Giai đoạn 2. Thực tế quyền truy cập quyết định điều này:

| Loại bài nguồn | Đường lấy hợp lệ | Điều kiện |
|---|---|---|
| Bài trên Page **bạn quản trị** | Graph API `/page-id/posts` với Page access token | Quyền `pages_read_engagement`; app ở Development mode là đủ nếu bạn là admin Page |
| Bài của **chính bạn** trên profile | Graph API `/{user-id}/posts` | Quyền `user_posts`, app dev mode |
| Bài Page công khai **của người khác** | `Page Public Content Access` | Phải qua **App Review**, và Meta giới hạn feature này cho một số trường hợp; không đảm bảo được duyệt |
| Bài cá nhân người khác / group kín | **Không có đường API** | Không làm, không scrape |

Hệ quả cho kế hoạch:

1. `ManualContentAdapter` **không phải fallback phụ** — nó là luồng chính, phải làm tử tế ngay từ Giai đoạn 1 (ô dán text, dán URL, hiển thị rõ `fetch_method=manual`, giữ `source_url` để truy vết).
2. `PublicPageAdapter` (scrape HTML) **chỉ làm nếu thật sự cần** và phải nằm sau SSRF guard. Không dựng sản phẩm quanh nó — đúng như spec §3.2.
3. Không scrape bằng browser automation: vi phạm ToS và tạo rủi ro pháp lý cho chính bạn.
4. Đường Graph API vẫn làm, nhưng đặt **sau** khi pipeline publish đã chạy được — nó không nằm trên critical path.

> Tham chiếu: [Page Public Content Access](https://developers.facebook.com/documentation/development/features-reference/page-public-content-access), [Page Graph API](https://developers.facebook.com/docs/graph-api/reference/page) — chỉ dữ liệu thuộc Page mà app có quyền mới đọc được.

### 2.2 X API là pay-per-use, và post có link đắt gấp 13 lần

Spec §13.1 dùng ví dụ $0.015/post. Bảng giá chính thức hiện tại:

| Hành động | Đơn giá |
|---|---|
| `Post: Create` | $0.015 / request |
| **`Post: Create (with URL)`** | **$0.200 / request** |
| `Posts: Read` | $0.005 / resource |
| `GET /2/users/{id}/tweets` (Owned Read, bài của chính mình) | $0.001 / resource |

Không còn gói Free/Basic/Pro theo tháng — nạp credit, có spending limit.

**Chi phí thực của một job:**

| Thread | Không có link | Có 1 post chứa link |
|---:|---:|---:|
| 3 post | $0.045 | $0.230 |
| 5 post | $0.075 | $0.260 |
| 10 post | $0.150 | $0.335 |
| 20 post | $0.300 | $0.485 |

Nội dung Facebook rất hay chứa link (bài chia sẻ, bài có nguồn) → đây là khoản chi phối. Việc cần làm:

1. **Đếm link theo từng post** trước khi publish (cùng bộ regex nhận URL đã dùng cho bộ đếm ký tự).
2. **Ước tính chi phí** hiển thị trên màn hình preview: `~$0.26 (5 post, 1 post có link)`.
3. **Cảnh báo** nếu chi phí job vượt ngưỡng cấu hình (`COST_WARN_USD`, mặc định $0.50).
4. **Chính sách link** (setting `link_policy`):
   - `keep` — giữ nguyên vị trí.
   - `move_to_last` — gom link về post cuối, để thread chỉ có 1 post bị phụ phí.
   - `strip_params` — bỏ `utm_*`, `fbclid`, `gclid` trước khi đếm và đăng (không đổi giá, nhưng sạch hơn).
5. Ghi `api_usage` từng request + chi phí vào DB, hiển thị tổng theo tháng trên Dashboard.

> Tham chiếu: [X API pay-per-usage pricing](https://docs.x.com/x-api/getting-started/pricing).

### 2.3 Bộ đếm ký tự: dùng thư viện, không tự viết

Quy tắc chính thức (đã đối chiếu tài liệu X):

| Loại | Trọng số | Ghi chú |
|---|---:|---|
| Latin, dấu câu, ký hiệu thường | 1 | |
| Emoji | 2 | Cả cụm ZWJ, skin tone, cờ — **2**, không phải 2×số codepoint |
| CJK | 2 | Trần 140 ký tự |
| Unicode khác | 2 (mặc định) | **Không phải 1** — điểm này hay bị làm sai |
| URL | 23 | Bất kể độ dài |

Thêm: chuẩn hoá **NFC** trước khi đếm (tiếng Việt NFD sẽ đếm sai); `@mention` tự động ở đầu câu trả lời không tính.

Tài liệu X đưa ví dụ Python chính thức:

```python
from twitter_text import parse_tweet
result = parse_tweet("Hello, world! 👋")
```

**Việc phải làm ở Giai đoạn 1:**
1. Cài `twitter-text` (Python), xác nhận `parse_tweet` tồn tại và trả `weightedLength`.
2. Viết `app/splitter/counter.py` bọc thư viện, **không** gọi trực tiếp rải rác trong code.
3. Nếu API thư viện khác kỳ vọng hoặc thiếu: giữ interface, tự implement theo config trọng số + Unicode range, và **đối chiếu với bộ test vector** `parse_tweet.yml` trong repo [twitter/twitter-text](https://github.com/twitter/twitter-text) (conformance suite).
4. Không dùng `len()`. Không tự đếm codepoint.

---

## 3. Kiến trúc triển khai

Giữ nguyên **Modular Monolith + worker độc lập** như spec §20. Không microservices.

```
┌─────────────────────────────────────────────┐
│ Browser: HTML + Tailwind + vanilla JS       │
│  5 màn hình + SSE client                    │
└──────────────────┬──────────────────────────┘
                   │ HTTP
┌──────────────────▼──────────────────────────┐
│ web (FastAPI + Uvicorn)                     │
│  api/ source·jobs·settings·accounts·oauth   │
│  auth: session cookie, Argon2id             │
└──────────────────┬──────────────────────────┘
                   │ ghi job PENDING
┌──────────────────▼──────────────────────────┐
│ SQLite (WAL) — app.db                       │
│  jobs · thread_posts · source_posts ·       │
│  accounts · settings · logs · api_usage     │
└──────────────────┬──────────────────────────┘
                   │ claim bằng lease
┌──────────────────▼──────────────────────────┐
│ worker (process riêng)                      │
│  fetch → normalize → [AI] → split →         │
│  validate → publish tuần tự → ghi từng bước │
└──────────────────┬──────────────────────────┘
                   │ HTTPS
        ┌──────────┴──────────┐
        ▼                     ▼
   Facebook Graph         X API v2
   (tuỳ chọn)          POST /2/tweets
```

### 3.1 Cây thư mục

Theo spec §14, bổ sung: `app/splitter/cli.py` (thử splitter bằng dòng lệnh), `app/cost.py` (ước tính chi phí), `tests/fixtures/` (corpus văn bản Việt), `tests/mock_x/` (mock server).

### 3.2 Bổ sung schema (delta so với spec §7)

Spec đã đủ bảng. Cần thêm các cột sau, mỗi cột có lý do cụ thể:

| Bảng | Cột thêm | Lý do |
|---|---|---|
| `publishing_jobs` | `stage` (`fetch`/`ai`/`split`/`publish`) | `status` 7 giá trị không đủ để hiện tiến độ; tách `stage` khỏi `status` để không phá state machine |
| `publishing_jobs` | `lease_owner`, `lease_expires_at` | Worker claim job, tránh 2 process xử lý cùng job (spec §10) |
| `publishing_jobs` | `fingerprint` (unique) | Chống trùng nguồn (spec §11.1), chặn ở tầng DB chứ không chỉ logic |
| `publishing_jobs` | `estimated_cost_usd`, `actual_cost_usd` | §2.2 |
| `thread_posts` | `text_hash`, `attempt_started_at`, `x_created_at` | Đối soát trạng thái `UNKNOWN` (§4.3) |
| `thread_posts` | `has_url` (bool) | Cảnh báo chi phí trước khi gửi |
| `social_accounts` | `token_scopes`, `last_refreshed_at` | Kiểm tra scope trước khi publish thay vì đoán |
| `source_posts` | `is_manual`, `fetch_warnings` | Dán tay và dấu hiệu "bài bị cắt" phải truy vết được |
| *(mới)* `api_usage` | `endpoint`, `cost_usd`, `at` | Đối soát chi phí với Developer Console |

State của post: `PENDING` → `PUBLISHING` → `PUBLISHED` | `FAILED` | `UNKNOWN` | `SKIPPED`.
State của job: đúng 7 giá trị spec §6.3.

### 3.3 Hàng đợi trên SQLite

Không Redis. Cơ chế claim:

```sql
PRAGMA journal_mode=WAL;
PRAGMA busy_timeout=5000;

BEGIN IMMEDIATE;
UPDATE publishing_jobs
   SET lease_owner = :worker_id,
       lease_expires_at = :now_plus_120s,
       status = 'PUBLISHING'
 WHERE id = (
   SELECT id FROM publishing_jobs
    WHERE (status = 'PENDING' AND stage = 'publish')
       OR (status = 'PUBLISHING' AND lease_expires_at < :now)  -- job mồ côi do crash
    ORDER BY created_at
    LIMIT 1)
   AND (lease_owner IS NULL OR lease_expires_at < :now);
COMMIT;
```

Worker gia hạn lease mỗi 30s trong lúc chạy. Một job chỉ được claim bởi một worker (MVP: 1 worker là đủ, nhưng cơ chế phải đúng ngay từ đầu để không phải sửa sau).

---

## 4. Ba thuật toán khó — thiết kế chi tiết trước khi code

Đây là chỗ dễ sai nhất. Mỗi mục dưới đây phải có test riêng trước khi ghép vào pipeline.

### 4.1 Đánh số ổn định (suffix stabilization)

Vấn đề: `" 1/9"` dài 4 ký tự, `" 10/12"` dài 7. Khi số post vượt 9, hậu tố dài thêm → một số post vượt 280 → tách thêm → tổng lại đổi → hậu tố lại đổi. Vòng lặp có thể không hội tụ.

Cách làm chắc chắn hội tụ: **đặt trước ngân sách hậu tố cố định**.

```
SUFFIX_RESERVE = 8      # đủ cho " (999/999)" — thread v1 không thể dài hơn
CONTENT_BUDGET = 280 - SUFFIX_RESERVE   # = 272
1. Chia nội dung với trần 272 (không đánh số).
2. n = len(posts).
3. Ghép hậu tố thật " i/n" cho từng post.
4. Kiểm tra: mọi post ≤ 280. Vì hậu tố thật ≤ 8 và nội dung ≤ 272, luôn đúng.
5. Nếu n > 999 → báo lỗi rõ ràng (không câm lặng cắt bớt).
```

Đánh đổi: mất 8 ký tự mỗi post (2,9%). Chấp nhận được, và **đổi lấy tính dừng và tính tất định**. Nếu sau này cần tối ưu, có thể làm bước "nén lại": sau khi có `n` thật, thử chia lại với `len(f" {n}/{n}")` và chỉ nhận nếu vẫn hội tụ sau ≤3 vòng.

Bắt buộc: `numbering.py` phải tất định — cùng input + config → cùng output, kể cả thứ tự.

### 4.2 Tách câu tiếng Việt

`nltk`/`spacy` không có model tiếng Việt tốt mặc định và nặng. Viết tokenizer luật, đủ dùng và kiểm soát được:

| Tình huống | Xử lý |
|---|---|
| `.` `!` `?` `…` kết thúc câu, theo sau là khoảng trắng + chữ hoa | Cắt |
| Viết tắt: `TP.HCM`, `PGS.TS`, `v.v.`, `Mr.`, `e.g.` | Danh sách chặn, không cắt |
| Số thập phân, giờ: `3.5`, `14.30`, `1.000.000` | Không cắt khi `.` kẹp giữa 2 chữ số |
| Dấu đóng ngoặc/kép sau dấu câu: `!"`, `?”`, `.)` | Gộp vào câu trước |
| Đoạn văn (`\n\n`) | Ranh giới ưu tiên cao, giữ nguyên cấu trúc |
| Emoji cuối câu | Gộp vào câu trước |
| Xuống dòng đơn trong 1 đoạn | Giữ như ranh giới mềm |

Thứ tự ưu tiên cắt (theo spec §5.3, đã hợp lý): câu → đoạn → `;:,—` → khoảng trắng → cắt giữa từ (chỉ khi từ dài hơn cả ngân sách).

Tuyệt đối không cắt vào giữa: URL, email, `@handle`, `#hashtag`, cụm emoji ZWJ. Cách làm: khi tokenize, đánh dấu các span "nguyên tử" (atomic span) rồi coi mỗi span là 1 đơn vị không thể chia khi xét ranh giới.

### 4.3 Đối soát trạng thái `UNKNOWN` (chống đăng trùng)

Đây là yêu cầu production quan trọng nhất và spec chỉ nói nguyên tắc, chưa nói cách. `POST /2/tweets` **không có idempotency key** → phải đối soát bằng đọc lại.

Quy trình cho mỗi post:

```
1. TRƯỚC khi gửi:
   - UPDATE thread_posts SET status='PUBLISHING',
       attempt_started_at=now(), retry_count=retry_count+1
     (commit ngay — nếu process chết ở đây, lần sau biết là "đã gửi")
2. Gửi POST /2/tweets.
3a. 2xx → lưu x_post_id, status='PUBLISHED'. Sang post kế.
3b. 4xx xác định (400/403/401 sau khi refresh) → status='FAILED', job PARTIAL/FAILED. DỪNG.
3c. Timeout / mất kết nối / 5xx → status='UNKNOWN'. KHÔNG retry ngay.
4. Đối soát (chỉ khi UNKNOWN):
   a. GET /2/users/{me}/tweets?since_id={parent_x_post_id}&max_results=20
      (Owned Read, $0.001/post — rẻ)
   b. Lọc post tạo trong khoảng [attempt_started_at - 60s, now + 60s].
   c. So khớp: text đã NFC + bỏ khoảng trắng thừa; hoặc text_hash bằng nhau.
   d. Tìm thấy → gán x_post_id thật, status='PUBLISHED'. Không đăng lại.
   e. Không thấy → chờ 60s, lặp bước 4 một lần nữa.
   f. Vẫn không thấy → giữ UNKNOWN, job dừng, hiện nút
      "Đã kiểm tra, tiếp tục đăng post này" cho người dùng bấm tay.
      KHÔNG tự động đăng lại — thà dừng còn hơn trùng.
```

Ghi chú thi công: endpoint `GET /2/users/{id}/tweets` có tham số `exclude` — nhớ **không** loại `replies`, vì các post trong thread chính là reply của chính mình. Phải xác nhận hành vi này khi implement (bước 0 của Giai đoạn 3).

---

## 5. Lộ trình 7 giai đoạn

Mỗi giai đoạn có **cổng thoát (exit gate)**. Không qua cổng thì không sang giai đoạn sau — đây là cách duy nhất để không phải viết lại splitter khi đã có UI.

### Giai đoạn 0 — Khung dự án (0,5–1 ngày)

| Việc | Chi tiết |
|---|---|
| Khởi tạo repo | `pyproject.toml` (hoặc `requirements.txt` như spec), `.gitignore`, `.env.example` đầy đủ biến ở spec §15.1 |
| Config | `pydantic-settings`, fail-fast nếu thiếu `APP_SECRET_KEY`/`ENCRYPTION_KEY` |
| Logging | JSON log, filter che token (`access_token`, `refresh_token`, `password`) — viết test cho filter này |
| DB | SQLAlchemy 2 + Alembic init, migration đầu tiên đủ 8 bảng |
| Health | `GET /api/health` trả version + trạng thái DB + worker heartbeat |
| CI | ruff + pytest; chạy local bằng `pre-commit` |
| Docker | `Dockerfile` dev, `docker-compose.yml` có `web` + `worker` |

**Cổng:** `docker compose up` → web trả 200, worker log "polling", migration chạy sạch từ DB rỗng.

### Giai đoạn 1 — Splitter + Normalizer + Dán tay (5 ngày) ⭐ critical path

Làm trước vì **không phụ thuộc bên ngoài nào** và là lõi sản phẩm.

| Ngày | Việc |
|---|---|
| 1 | `normalizer.py`: NFC, `\r\n`→`\n`, bỏ control char, gộp khoảng trắng thừa nhưng giữ `\n\n`; tính `content_hash`; lưu `original_content` bất biến |
| 1 | `counter.py`: bọc `twitter_text.parse_tweet`, hàm `weighted_length(text)`, `count_urls(text)`, `has_url(text)`; fallback theo config nếu thiếu thư viện |
| 2 | `url_parser.py` (dùng chung với splitter): regex nhận URL theo đặc tả twitter-text, đánh dấu atomic span |
| 2–3 | `sentence_tokenizer.py` theo §4.2 + bảng test tiếng Việt |
| 3–4 | `segmenter.py`: cắt theo ưu tiên, atomic span, split từ dài |
| 4 | `numbering.py` theo §4.1; `validator.py`: 7 điều kiện spec §5.5 |
| 5 | `cli.py`: `python -m app.splitter.cli --file bai.txt --numbering` in ra từng post kèm trọng số; corpus test |
| 5 | Luồng "dán tay": service nhận text → normalize → split → preview (chưa cần DB job) |

**Bộ test bắt buộc (spec §16.1 + bổ sung):**

| Case | Kỳ vọng |
|---|---|
| Bài tiếng Việt 2.000 từ có dấu, nhiều đoạn | Chia đúng, ghép lại == bản gốc đã normalize |
| `"Xin chào 👋👨‍👩‍👧‍👦🇻🇳"` | Mỗi emoji = 2, tổng = 9 + 6 = 15 |
| `"Xem https://example.com/rất/dài/... "` | URL = 23, không bị cắt giữa |
| 1.000 chữ Hán/Nhật | 140 ký tự/post |
| Bài 9 post vs 10 post | Hậu tố vẫn nằm trong 280 (bẫy `1/9` → `10/10`) |
| 1 từ dài 400 ký tự không khoảng trắng | Cắt giữa từ, không mất ký tự |
| Text rỗng / chỉ có emoji / chỉ có URL | Không tạo post rỗng, không có post chỉ chứa hậu tố |
| Chạy 2 lần cùng input | Hash output giống nhau (tất định) |
| 500 ký tự tiếng Việt NFD | Sau NFC đếm đúng |
| Vector `parse_tweet.yml` từ conformance suite | Tất cả pass |

Định nghĩa hoàn thành: `AC06`, `AC07`, `AC08` có test tự động pass; `pytest --cov app/splitter` ≥ 90%; không còn `len(` nào dùng để kiểm tra giới hạn.

### Giai đoạn 2 — X Publisher (6 ngày) ⭐ rủi ro kỹ thuật cao nhất

Bắt đầu **xin X developer app + nạp credit từ Ngày 1 của Giai đoạn 0** (chờ duyệt + callback URL). Trong lúc chờ thì làm trên mock.

| Ngày | Việc |
|---|---|
| 0 | Khảo sát: xác nhận shape response `POST /2/tweets`, hành vi `exclude=replies` của `/users/{id}/tweets`, header rate limit. Ghi lại vào `docs/x-api-notes.md` |
| 1 | `oauth.py`: Authorization Code + PKCE (`code_verifier` 43–128 ký tự, `state` chống CSRF), callback, lưu token |
| 1 | `encryption.py`: AES-GCM (hoặc Fernet) với `ENCRYPTION_KEY`; round-trip test; không log plaintext |
| 2 | `x_client.py` (httpx): timeout 15s, phân loại lỗi theo spec §6.5, refresh tự động khi 401, backoff 5 lần cho 5xx, đọc `Retry-After`/`x-rate-limit-reset` cho 429 |
| 3 | `x_publisher.py`: publish tuần tự, persist-before-send, resume từ post chưa publish cuối cùng |
| 3–4 | Đối soát `UNKNOWN` theo §4.3 |
| 4 | Mock X server (`respx` hoặc FastAPI riêng): giả lập được 200/429/500/timeout/401-hết-refresh |
| 5 | Chống trùng: fingerprint `SHA256(canonical_url + content_hash)` unique; chặn auto-publish nếu đã có job COMPLETED; nút Force Republish |
| 5–6 | Chạy thật trên **tài khoản X test** (7 post), sau đó xoá post |

**Cổng:**
- Thread 20 post trên mock: đúng thứ tự, reply chain đúng.
- Kill worker ở post 7/10 → restart → chỉ đăng post 8,9,10; không trùng (test tự động, đây là `AC12`/`AC13`).
- Mock trả timeout nhưng thực tế đã tạo post → hệ thống phát hiện qua đối soát, không đăng lại.
- 1 thread thật trên tài khoản test thành công; xác nhận reply chain trên X web.

### Giai đoạn 3 — Facebook Fetcher (3 ngày)

| Ngày | Việc |
|---|---|
| 1 | `facebook_parser.py`: nhận 7 dạng URL ở spec §3.1, chuẩn hoá host (`m.`/`web.`/`www.`), bỏ `__cft__`, `__tn__`, `ref`, giữ `story_fbid`/`id`; trả `canonical_url`, `post_id`, `kind` (`text`/`photo`/`video`/`unknown`) |
| 1 | `base.py`: interface adapter `fetch(url) -> FetchResult`; `FetchResult` đúng shape spec §3.4, field không lấy được = `null` |
| 2 | `graph_api.py`: Page token / user token; map lỗi Meta (190 token hết hạn, 10/200 thiếu quyền, 4 rate limit, 100 tham số sai) thành lỗi nội bộ có thông điệp tiếng Việt |
| 2 | SSRF guard: allowlist domain (`facebook.com`, `fb.com`, `fb.watch`), resolve DNS và chặn private/loopback/link-local/link-IPv6, kiểm tra **từng hop** redirect, giới hạn 2MB và 10s, không chạy JS, không tải file |
| 3 | Phát hiện nội dung bị cắt: kết thúc bằng `…`, `Xem thêm`, `See more`, hoặc độ dài bất thường → `fetch_warnings=['truncated']` → **chặn auto-publish** |
| 3 | `public_page.py`: **chỉ làm nếu bạn xác nhận cần**. BeautifulSoup, chỉ lấy og:description + `data-ad-preview="message"`; coi là best-effort, đánh dấu `fetch_method='public_html'` |

**Cổng:** URL rác/domain lạ bị 422; 3 URL thật (Page của bạn, Page công khai, bài cá nhân) cho kết quả phân loại đúng — kể cả khi kết quả là "không lấy được, chuyển dán tay"; bài bị cắt không thể auto-publish (`AC02` + safeguard §9.2).

### Giai đoạn 4 — API + Dashboard (5 ngày)

| Ngày | Việc |
|---|---|
| 1 | 16 endpoint theo spec §8; Pydantic schema chặt; session auth Argon2id + CSRF |
| 1 | `job_service.py`: tạo job idempotent, validate trước khi ghi PENDING |
| 2 | Worker ghép pipeline: fetch → normalize → [AI] → split → validate → publish; ghi `stage` sau mỗi bước |
| 2 | SSE `/api/jobs/{id}/events`: `stage`, `published_posts/total_posts`, `error`; có heartbeat để proxy không cắt |
| 3 | 5 màn hình: Dashboard (nhập URL + dán tay), Jobs, Job Detail, Settings, Connections |
| 3 | **Thread preview có sửa tay**: cho phép sửa text từng post, xem trọng số realtime, đếm link, cảnh báo chi phí. Spec chưa có — nhưng cần, vì splitter tự động không thể đúng 100% với văn bản thật, và sửa trước khi đăng tốt hơn nhiều so với xoá thread đã đăng |
| 4 | Trang lịch sử + link tới post trên X + chi phí từng job |
| 5 | Empty state, thông báo lỗi tiếng Việt, responsive, kiểm tra accessibility cơ bản |

**Cổng:** Chạy trọn luồng trên UI với mock X; SSE hiện tiến độ từng post; reload giữa chừng vẫn thấy đúng trạng thái (`AC14`).

### Giai đoạn 5 — AI tuỳ chọn (2–3 ngày, có thể cắt khỏi v1)

| Việc | Chi tiết |
|---|---|
| Adapter | `ai/base.py` interface; `provider.py` cho OpenAI-compatible (đổi base_url/model bằng config) |
| Prompt | 2 mode: `optimize` (giữ nghĩa) và `summarize` (được đổi cấu trúc); system prompt cấm thêm số liệu/hashtag/ý kiến |
| Structured output | ép JSON schema `{optimized_content, changes[], meaning_preserved}`; validate bằng Pydantic; retry 2 lần rồi bỏ |
| **Kiểm định chống bịa** | So token: mọi **số, %, năm, tên riêng, URL** trong bản AI phải xuất hiện ở bản gốc; nếu có token lạ → chặn job, báo rõ chỗ lệch |
| Ranh giới | AI không được gọi nếu `ai_enabled=false`; AI off → `processed_content` phải **byte-identical** với bản normalize (`AC04`) |
| Chi phí | log token in/out, ước tính USD, hiện trên job detail |

**Cổng:** `AC04` pass (so sánh byte); bật AI với 5 bài thật, đọc kỹ output — nếu thấy bịa số liệu thì siết prompt/validator; AI lỗi → job dừng, không publish bản dở.

### Giai đoạn 6 — Production (3–4 ngày)

| Việc | Chi tiết |
|---|---|
| Docker | `web` + `worker` + `caddy` (HTTPS tự động), healthcheck, `depends_on` đúng thứ tự, restart policy |
| Volume | `/data` chứa `app.db`, key, log; backup không nằm cùng volume |
| Backup | script `sqlite3 .backup` + mã hoá + xoay vòng 7 ngày; **test restore thật** một lần |
| Hardening | `.env` quyền 600; DB 600; không expose worker; `AUTO_PUBLISH` mặc định cân nhắc lại (xem §9) |
| Runbook | `docs/runbook.md`: job kẹt, token hết hạn, đối soát UNKNOWN, restore backup, xoay key |
| E2E | 1 bài thật, 1 thread thật, kiểm tra reply chain + lịch sử + chi phí |

**Cổng:** `AC01`–`AC15` pass (§7); restore từ backup ra máy sạch thành công; app chạy 48h không rò rỉ memory.

---

## 6. Phương án B — MVP 1 tuần (khuyến nghị làm trước)

| Ngày | Nội dung |
|---|---|
| 1–2 | Normalizer + counter + splitter + numbering + validator (dùng lại nguyên Giai đoạn 1) |
| 3 | OAuth PKCE + lưu token mã hoá + publish thread thật |
| 4 | Job/thread_post trong DB + resume + chống trùng |
| 5 | 1 trang duy nhất: dán text → preview → sửa → đăng → xem kết quả |
| 6–7 | Đóng gói Docker + chạy thật 5 bài + sửa lỗi |

Bỏ: Facebook fetcher, AI, SSE, Settings UI, 4/5 màn hình.
Được: công cụ dùng được ngay, và **toàn bộ phần khó nhất (splitter + publisher) đã xong và đã kiểm chứng bằng bài thật**. Sau đó Giai đoạn 3–5 chỉ là cộng thêm, không phải sửa lõi.

Đây là lý do tôi khuyến nghị B trước A: rủi ro của dự án tập trung ở Facebook (không kiểm soát được) và ở việc publish trùng (không thấy được khi chỉ test). Cả hai đều không cản trở việc có một công cụ chạy được trong 1 tuần.

---

## 7. Truy vết acceptance criteria → kiểm thử

| ID | Kiểm chứng bằng | Giai đoạn |
|---|---|---|
| AC01 Nhận URL hợp lệ | unit test parser, 7 dạng + 10 URL rác | 3 |
| AC02 Lấy nội dung được phép | integration test với 3 loại nguồn; case "không lấy được" trả lỗi rõ | 3 |
| AC03 Giữ Unicode | test NFC/NFD, emoji, tiếng Việt có dấu | 1 |
| AC04 AI off giữ nguyên gốc | so sánh byte `processed_content == normalize(original)` | 5 |
| AC05 AI on giữ nghĩa + validate | bộ 5 bài + kiểm định token số/tên riêng | 5 |
| AC06 Mọi post ≤ 280 | validator chạy trên mọi output; property test 200 bài ngẫu nhiên | 1 |
| AC07 Hậu tố nằm trong giới hạn | test bẫy 9→10, 99→100 | 1 |
| AC08 Không mất/không lặp nội dung | ghép lại các post, so với bản gốc đã bỏ hậu tố | 1 |
| AC09 Kết nối X | OAuth flow test + chạy thật 1 lần | 2 |
| AC10 Auto publish sau validate | test: validate fail → không có request nào được gửi | 2, 4 |
| AC11 Thứ tự + reply chain | mock X ghi lại payload, assert `in_reply_to_tweet_id` từng bước | 2 |
| AC12 Resume đúng post | test kill worker ở 7/10 | 2 |
| AC13 Không tự đăng trùng | test fingerprint trùng + test UNKNOWN đối soát thấy post | 2 |
| AC14 Có lịch sử | E2E UI | 4 |
| AC15 Không lộ token | test log filter + test response API không chứa token | 0, 2 |

---

## 8. Lịch tổng và mốc

| Tuần | Giai đoạn | Mốc kiểm chứng được |
|---|---|---|
| 1 | G0 + G1 | **M1:** CLI chia một bài tiếng Việt thật thành thread, mọi post ≤ 280, không mất chữ |
| 2 | G2 | **M2:** Một thread thật lên X, reply chain đúng, resume không trùng |
| 3 | G3 + đầu G4 | **M3:** URL Facebook (hoặc dán tay) → thread trên X, chạy end-to-end |
| 4 | G4 | **M4:** Dashboard đầy đủ, SSE, lịch sử, preview sửa được |
| 5 | G5 + G6 | **M5:** Bản production trên VPS, backup + runbook, AC01–AC15 pass |

Đường găng (critical path): `counter → tokenizer → segmenter → numbering → validator → publisher → resume/đối soát`. Mọi thứ khác (UI, AI, Facebook) đều có thể trượt mà không chặn ngày ship.

Nếu làm part-time (20h/tuần): nhân đôi → 9–10 tuần.

---

## 9. Rủi ro và cách xử lý

| Rủi ro | Khả năng | Tác động | Xử lý |
|---|---|---|---|
| Không đọc được bài Facebook mong muốn | **Cao** | Sản phẩm mất phần "tự động lấy bài" | Dán tay là luồng chính; nói rõ giới hạn với người dùng ngay trên UI, không hứa hẹn |
| App Review Meta bị từ chối | Cao | Mất 1–3 tuần | Không đặt trên critical path; chỉ làm nếu thật cần |
| Publish trùng bài | Trung bình | Rất xấu (phải xoá tay, mất uy tín) | Đối soát UNKNOWN trước mọi retry; lease + persist-before-send; test kill-worker |
| Chi phí X vượt dự kiến do link | **Cao** | $0.20/post có link | Ước tính trước khi đăng, `link_policy`, cảnh báo, `spending limit` trong Console |
| Thư viện `twitter_text` thiếu/sai | Trung bình | Post bị X từ chối 400 | Bọc interface, đối chiếu conformance vector, có fallback tự implement |
| OAuth callback bị chặn (không có HTTPS công khai) | Trung bình | Không kết nối được X khi dev | Dùng tunnel (Cloudflare Tunnel/ngrok) hoặc VPS dev từ sớm — làm ở G0, đừng để đến G2 |
| Token X hết hạn, `offline.access` không được cấp | Trung bình | Job dừng giữa thread | Kiểm tra `token_scopes` ngay sau callback; hiện cảnh báo trên Connections; refresh trước khi hết hạn 5 phút |
| SQLite lock khi web + worker cùng ghi | Trung bình | Lỗi 500 ngẫu nhiên | WAL + `busy_timeout` + transaction ngắn; không giữ transaction khi gọi HTTP ra ngoài |
| Tự động đăng khi chưa muốn | Thấp nhưng nghiêm trọng | Bài sai lên X công khai | `AUTO_PUBLISH` mặc định **false** cho lần chạy đầu tiên của mỗi installation; chỉ bật sau khi người dùng đã xem 1 preview thành công. Spec đặt mặc định true — tôi đề nghị đổi, vì đây là hành động không thể thu hồi |

---

## 10. Việc bạn cần chuẩn bị (chặn tiến độ nếu thiếu)

| # | Việc | Khi nào cần | Ghi chú |
|---|---|---|---|
| 1 | **X developer account + app** (OAuth 2.0, callback URL, quyền `tweet.read/write`, `users.read`, `offline.access`) | Trước Giai đoạn 2 (Ngày 5) | Làm ngay Ngày 1 vì có thời gian chờ |
| 2 | **Credit X API** (~$20–50) + đặt **spending limit** | Trước khi chạy thật | Pay-per-use; nhớ phụ phí $0.20/post có link |
| 3 | **Tài khoản X test** riêng để thử | Giai đoạn 2 | Đừng thử trên tài khoản chính |
| 4 | **1 URL Facebook mẫu** thuộc loại bạn thực sự muốn dùng | Giai đoạn 3 | Cho biết có cần Graph API hay chỉ cần dán tay |
| 5 | **Meta app + App Review** (chỉ nếu cần đọc Page công khai) | Trước Giai đoạn 3 | 1–3 tuần; nếu không có → chỉ dán tay |
| 6 | **VPS + domain** (nếu chạy ngoài máy local) | Trước Giai đoạn 6 | OAuth callback cần URL HTTPS công khai |
| 7 | **API key AI** (nếu bật AI) | Giai đoạn 5 | OpenAI hoặc tương thích |

---

## 11. Ba câu hỏi cần bạn quyết

1. **Nguồn bài Facebook thực tế là gì?** (a) Page tôi quản trị, (b) bài cá nhân của tôi, (c) Page công khai của người khác, (d) bài trong group. Câu trả lời quyết định Giai đoạn 3 có cần Graph API + App Review hay chỉ cần dán tay — chênh nhau 1–3 tuần.
2. **Làm phương án B (MVP 1 tuần, dán tay) trước, hay làm đủ 5 tuần theo spec?** Tôi khuyến nghị B trước.
3. **`AUTO_PUBLISH` mặc định true hay false?** Spec ghi true; tôi đề nghị false cho lần đầu, bật sau khi bạn đã duyệt 1 preview.

---

## 12. Định nghĩa "xong" của v1

- Một bài Facebook thật (hoặc text dán tay) → thread trên X, đúng thứ tự, đúng reply chain, không mất chữ.
- Mọi post ≤ 280 trọng số, kể cả khi có emoji, tiếng Việt, CJK, URL.
- Giết worker giữa thread → restart → hoàn tất đúng, không trùng.
- Không có token nào xuất hiện trong log hoặc response API.
- Chi phí mỗi job hiển thị trước và sau khi đăng.
- Backup đã được restore thử thành công ít nhất một lần.
- `AC01`–`AC15` có test tương ứng; `pytest` xanh; `ruff` sạch.
