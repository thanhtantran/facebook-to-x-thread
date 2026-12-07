# Facebook → X Thread Publisher

[English](README-en.md) · Tiếng Việt

Dán nội dung Facebook → xem trước thread theo giới hạn 280 ký tự có trọng số → đăng chuỗi trả lời lên X → xem lịch sử. Dành cho một người dùng, một tài khoản X.

## Cài đặt

Linux ARM64/aarch64 (Orange Pi), Python 3.12+ và [uv](https://docs.astral.sh/uv/getting-started/installation/). Chạy tại thư mục repo; nếu đã có `.venv` thì dùng lại, không tạo đè.

```sh
uv python install 3.12
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
# Chỉ lần đầu, khi chưa có .env:
umask 077
.venv/bin/python -m scripts.bootstrap
chmod 600 .env
```

Bootstrap tạo khóa phiên, khóa mã hóa và mật khẩu admin (hiện một lần trên terminal riêng). Giữ `.env` và mật khẩu ngoài Git/chat. Các tùy chọn nằm trong [`.env.example`](.env.example).

```env
APP_ENV=development
APP_BASE_URL=http://192.168.88.3:8792
X_BACKEND=api
AUTO_PUBLISH=false
WORKER_INLINE=false
```

Giữ nguyên `APP_SECRET_KEY`, `ENCRYPTION_KEY`, `ADMIN_PASSWORD_HASH` đã sinh. Chạy một lệnh (chỉ một bản, không chạy worker riêng):

```sh
./start.sh
# Tùy chọn chỉ truy cập trên máy:
# HOST=127.0.0.1 PORT=8792 ./start.sh
```

Mở http://192.168.88.3:8792, đăng nhập `admin`. Script dùng `.venv`, tự chuyển về thư mục repo; app tự đọc `.env` và script tắt worker inline để tránh chạy trùng. **Ctrl+C dừng cả web và worker**; nếu một tiến trình thoát, tiến trình còn lại cũng dừng. Chạy lại lệnh sau khi sửa `.env`. Không tự khởi động khi reboot, không tự restart.

Mặc định `HOST=192.168.88.3`, `PORT=8792`; IP này phải có trên máy. Đặt `APP_BASE_URL` đúng URL truy cập và callback X tương ứng. HTTP LAN chỉ dùng trên mạng tin cậy với `APP_ENV=development`: mật khẩu/cookie không được mã hóa trên đường truyền. `HOST=0.0.0.0` mở trên mọi giao diện, không phải URL để truy cập; giới hạn bằng firewall, không mở cổng ra Internet. Truy cập từ xa qua SSH tunnel hoặc reverse proxy HTTPS; production cần HTTPS và `APP_ENV=production`.

## Chọn kết nối X

### API chính thức (mặc định)

Tạo app tại [X Developer](https://developer.x.com), bật OAuth 2.0 confidential web client với scope `tweet.read tweet.write users.read offline.access`. Cần quyền ghi và quyền truy cập/credit API.

```env
X_BACKEND=api
X_CLIENT_ID=your_client_id
X_CLIENT_SECRET=replace_locally
X_REDIRECT_URI=http://192.168.88.3:8792/x/callback
```

Callback trong X Developer phải trùng tuyệt đối với `X_REDIRECT_URI`. Khởi động lại web và worker, vào **Kết nối** để cấp quyền.

### CLI không chính thức (tùy chọn)

Dùng [jackwener/twitter-cli](https://github.com/jackwener/twitter-cli), không phải `bird`. Nếu chưa có CLI, cài `uv tool install twitter-cli`; nếu đã có, dùng bản hiện tại, không nâng cấp hay sửa cấu hình dùng chung. Lấy đường dẫn bằng `command -v twitter` (entrypoint Python tin cậy, không dùng shell wrapper).

Trong trình duyệt của bạn đã đăng nhập đúng tài khoản X: mở `https://x.com` → DevTools (F12) → **Application / Storage → Cookies → https://x.com**. Sao chép giá trị `auth_token` và `ct0` trực tiếp vào `.env` trên máy; **không gửi cookie qua chat, ảnh chụp hoặc Git**.

```env
X_BACKEND=twitter_cli
TWITTER_BIN=/absolute/path/to/twitter
TWITTER_USERNAME=your_handle
TWITTER_AUTH_TOKEN=replace_locally
TWITTER_CT0=replace_locally
```

Handle không có `@`; cookie quyết định tài khoản thật. Trạng thái “đã cấu hình” không xác minh cookie/handle. Không tự lấy cookie từ trình duyệt hoặc Agent Reach. Cookie là quyền đăng nhập, lưu dạng rõ trong `.env`: dùng `chmod 600 .env`, thu hồi phiên nếu lộ. **Khởi động lại cả web và worker** sau khi sửa `.env`.

## Lấy nội dung từ link Facebook

Dán link bài **công khai** vào ô “Link bài Facebook” rồi bấm **Lấy nội dung** — hoặc chỉ cần dán link khi ô nội dung còn trống, app tự lấy. Hệ thống đọc bài theo thứ tự:

1. `www.facebook.com/<bài>?_fb_noscript=1` — bản không JavaScript. Với bài công khai, Facebook có thể vẫn chèn tường đăng nhập, nhưng **dữ liệu bài nằm trong JSON bootstrap** của trang (`<script type="application/json">`), nên app vẫn lấy được **toàn bộ** nội dung kể cả bài dài, nhiều đoạn. Đây là đường chính.
2. `plugins/post.php` (bản nhúng) — ổn định nhưng Facebook **cắt bớt** bài dài và thêm “See more”; chỉ dùng khi đường 1 thất bại, kèm cảnh báo trong ô trạng thái.
3. `mbasic.facebook.com` và trang thường — dự phòng cuối.

App **tự khai** User-Agent (`compatible; facebook-to-x-thread/0.1`) thay vì giả trình duyệt: Facebook trả **HTTP 400** cho request khai là Chrome nhưng thiếu header đi kèm, nên UA tự khai + `Accept: text/html` là cách đúng và trung thực nhất.

Không đăng nhập và không dùng cookie tài khoản: app không gửi bất kỳ cookie nào.

- Chỉ nhận host Facebook; không tải host khác, không đi theo redirect ra ngoài `facebook.com`.
- Giới hạn 15 giây mỗi request và tổng 25 giây cho cả lần lấy; cùng một link được nhớ 10 phút.
- Nội dung điền vào ô soạn thảo để bạn đọc lại trước khi chia thread; bản ghi nguồn lưu `fetch_method` và `is_manual=false`.
- Bài trong group, video/reel, bài riêng tư, hoặc khi Facebook chặn IP máy chủ → báo lỗi rõ ràng và yêu cầu dán tay; app không đoán nội dung.

Nếu vẫn lỗi, chạy chẩn đoán ngay trên máy đó để xem đường nào bị chặn:

```bash
.venv/bin/python -m scripts.probe_facebook "https://www.facebook.com/.../posts/..."
```

Script in mã HTTP, số byte, nguồn trích xuất (HTML hay JSON) và độ dài nội dung từng đường (không in cookie).

Đọc bài công khai là cách không chính thức: Facebook có thể đổi cấu trúc hoặc chặn bất cứ lúc nào. Trên Orange Pi (IP nhà mạng) khả năng thành công cao hơn IP trung tâm dữ liệu, nhưng chưa được xác minh trong môi trường phát triển này.

## Giao diện và ngôn ngữ

- Nút **trăng / mặt trời** trên thanh trên đổi giao diện **sáng / tối**. Lựa chọn lưu trong cookie và `localStorage`, được áp trước khi trang vẽ nên không nháy trắng; không có JavaScript vẫn đổi được qua `/theme/dark` hoặc `/theme/light`.
- Nút **English / Tiếng Việt** đổi ngôn ngữ giao diện bằng cookie `lang` và dịch ở server, nên mọi trang (kể cả thông báo lỗi) nhất quán, không nhấp nháy. Lần đầu chưa chọn, app theo `Accept-Language` của trình duyệt; mặc định tiếng Việt.
- Chân trang: “Made with ♥ by [Tony Trần](https://tonytran.id.vn)” và Copyright © 2026.

## Xử lý nội dung bằng AI (tuỳ chọn)

Bật trong **Cài đặt → AI xử lý nội dung**. Năm trường theo đúng định dạng OpenAI:

| Trường | Ý nghĩa | Mặc định |
| --- | --- | --- |
| `LLM_URL` | Địa chỉ gốc hoặc endpoint đầy đủ | — |
| `LLM_API` | Khoá API (Bearer) | trống nếu máy chủ nội bộ không cần khoá |
| `LLM_MODEL` | Tên model: `gpt-4o-mini`, `llama3.1:8b`, `qwen2.5:7b` | — |
| `LLM_MAX_TOKENS` | Số token tối đa cho một lần viết lại (16–8192) | `512` |
| `LLM_REASONING_EFFORT` | Mức suy luận: `minimal` / `low` / `medium` / `high` | `low` |

### Hai nguồn cấu hình, một thứ tự ưu tiên

Cùng một cấu hình vừa nhập được trên web vừa khai báo được trong `.env` — **không có hai nguồn sự thật** vì thứ tự luôn là:

1. Giá trị đã lưu trong **Cài đặt** (bảng `settings` của database).
2. Biến môi trường / `.env`: `LLM_URL`, `LLM_API`, `LLM_MODEL`, `LLM_MAX_TOKENS`, `LLM_REASONING_EFFORT`.
3. Mặc định trong code: `max_tokens = 512`, `reasoning_effort = low`.

Ô nào để trống trên web thì lấy từ `.env`, nên hai tham số mới cũng có thể đặt sẵn ở `.env` cho máy mới. Nếu `.env` đã khai đủ `LLM_URL` + `LLM_MODEL` thì database tạo mới sẽ **bật AI sẵn**; bạn vẫn tắt/mở được bằng checkbox trong Cài đặt.

Cách hoạt động:

- Nút **✨ Xử lý bằng AI** trên trang tạo thread gửi nội dung đang có tới `POST {LLM_URL}/chat/completions` (tự thêm `/v1` hoặc `/chat/completions` khi bạn nhập thiếu).
- Ô **Đầu ra** ngay cạnh nút chọn một trong hai: **Thread nhiều post** (giữ độ chi tiết, mỗi đoạn ≤ giới hạn ký tự) hoặc **Một post ngắn** (nén vào đúng một post X, tối đa 2 hashtag). Hai chế độ dùng hai prompt khác nhau.
- **Bài dài tự động tóm tắt nhiều bước**: bài tới 8.000 ký tự đi thẳng một lượt; dài hơn (tới 20.000 ký tự) được cắt thành phần ~6.000 ký tự, tóm tắt từng phần (giữ số liệu, tên riêng và link), rồi viết lại từ bản đã cô đọng. Mỗi phần là một lời gọi model, nên tốn thêm thời gian và tiền; giao diện báo “đã tóm tắt qua N bước”.
- Tham số gửi kèm: `max_tokens` và `reasoning_effort` **lấy từ Cài đặt** (mặc định 512 và `low`), `stream = false`. **Không gửi `temperature`** vì model reasoning của OpenAI từ chối tham số này (`temperature is disabled for this model`).
- Nếu máy chủ trả 400 vì không nhận một tham số, app tự gỡ đúng tham số đó rồi gọi lại (tối đa 3 lần); model đòi `max_completion_tokens` thì tự đổi tên. Bạn không phải sửa cấu hình.
- Prompt yêu cầu giữ nguyên ngôn ngữ bài gốc, không bịa số liệu/link, bỏ markdown, câu mở đầu đứng riêng, mỗi đoạn không vượt giới hạn ký tự; model trả JSON `{"content": "..."}` (có bóc code fence và lời dẫn thừa).
- Kết quả thay vào ô nội dung, kèm nút **Hoàn tác** để lấy lại bản gốc. Việc chia thread vẫn do công cụ nội bộ làm theo đúng trọng số ký tự của X.
- Nếu model bị cắt vì chạm `max_tokens`, app báo rõ “chạm giới hạn N token” thay vì lỗi sai định dạng khó hiểu — rút ngắn bài hoặc tăng `LLM_MAX_TOKENS` trong Cài đặt.
- Nút **Kiểm tra kết nối** dùng đúng URL/khoá/model/**max_tokens**/**reasoning_effort** đang nhập trên form, nên thử được trước khi lưu.
- `LLM_API` được mã hoá AES-256-GCM; giao diện chỉ hiện 4 ký tự cuối. Để trống khi lưu = giữ khoá cũ; muốn xoá thì tick “Xoá khoá đã lưu”.
- Job tạo từ nội dung AI ghi `ai_enabled = true` để phân biệt về sau.

Nội dung AI vẫn là bản nháp — luôn đọc lại trước khi đăng. `LLM_URL` do bạn nhập nên máy chủ sẽ gọi đúng địa chỉ đó: chỉ khai báo endpoint bạn tin cậy (kể cả `http://127.0.0.1:11434` cho Ollama).

Không cần migrate tay: khi khởi động, app tự thêm các cột `llm_url`, `llm_api`, `llm_model`, `llm_max_tokens`, `llm_reasoning_effort` vào bảng `settings` nếu database cũ chưa có.

## Xử lý link trong thread

Chọn ở **Cài đặt → Xử lý link** (và đổi được ngay trên trang soạn):

| Chính sách | Hành vi |
| --- | --- |
| `keep` | Giữ nguyên link ở đúng vị trí |
| `strip_params` | Bỏ `utm_*`/`fbclid`/`gclid`, giữ link |
| `first_post` | **Dồn mọi link về post đầu**, các post sau không còn link |

Vì sao có `first_post`: X từ chối (và tính phí riêng $0.200) với reply/cmt có link. Dồn link về post gốc là cách hợp lệ: post đầu là post mới nên được phép có link, các post sau là reply nên sạch link. Post đầu được cấp ít ngân sách ký tự hơn đúng bằng độ dài khối link, nên không bao giờ vượt giới hạn. Chính sách này cũng tự bỏ `utm_*`/`fbclid`. Nếu khối link quá dài (quá nhiều link cho một post), app báo lỗi rõ thay vì cắt link.

App **không** có kiểu “ngắt link” (`https ://abc.com`) để lọt bộ lọc của X: đó là né kiểm soát của nền tảng (rủi ro khoá tài khoản) và người đọc không bấm được.

## Giới hạn và an toàn

- Nội dung lấy tự động chỉ là bản nháp: luôn đọc lại trước khi đăng, và dán tay khi Facebook chặn. AI là tuỳ chọn và cũng chỉ tạo bản nháp; không tải media, không sửa từng đoạn sau chia. Nhiều ký tự tiếng Việt có trọng số 2.
- Không đổi backend/tài khoản khi còn job chờ, đang chạy, PARTIAL hoặc UNKNOWN.
- `UNKNOWN` nghĩa là chưa biết bài đã đăng hay chưa: mở X kiểm tra, không đăng lại để đoán. CLI không tự đối soát; nút Tiếp tục không xóa UNKNOWN. Chưa có UI xác nhận ID thủ công.
- CLI dùng API không chính thức: có thể hỏng, giới hạn tốc độ, vi phạm điều khoản hoặc bị hạn chế tài khoản. Chưa xác minh đăng thật trong lần triển khai này.
- Chi phí API chỉ là ước tính nội bộ, không phải hóa đơn; CLI hiển thị không áp dụng, không bảo đảm miễn phí.
- Sao lưu DB trong `data/` cùng khóa mã hóa an toàn. Không đưa bí mật vào log/báo lỗi.
