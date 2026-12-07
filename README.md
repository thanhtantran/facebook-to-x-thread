# Facebook → X Thread Publisher

[English](README-en.md) · Tiếng Việt

Dán nội dung hoặc link bài Facebook → xem trước thread đúng giới hạn ký tự có trọng số của X → đăng lần lượt → xem lịch sử. Tự host, một người dùng, một tài khoản X.

## Tính năng

- **Lấy bài từ link Facebook** công khai: đọc cả JSON bootstrap của trang nên không bị cắt như bản nhúng; thất bại thì báo lỗi rõ và cho dán tay.
- **Chia thread theo đúng luật X**: trọng số ký tự (tiếng Việt, emoji, link), đánh số `i/n`, ưu tiên ranh giới câu và đoạn.
- **Ba cách xử lý link**: giữ nguyên, bỏ `utm_*`/`fbclid`, hoặc dồn mọi link về post đầu để reply không bị X từ chối.
- **Xử lý bằng AI (tuỳ chọn)**: dùng mọi endpoint tương thích OpenAI, viết lại thành thread hoặc một post ngắn, bài dài tự tóm tắt nhiều bước.
- **Đăng qua X API chính thức** (OAuth 2.0) hoặc CLI không chính thức; worker nền, retry, trạng thái từng post.
- **Lịch sử job và chi phí ước tính**, cảnh báo khi vượt ngưỡng.
- **Giao diện sáng/tối, tiếng Việt/English**, lưu lựa chọn theo cookie.

## Bắt đầu nhanh

### Docker

```sh
cp .env.example .env && chmod 600 .env
docker compose build

# Sinh khoá bằng chính image, không cần Python trên máy
docker compose run --rm web python -m scripts.gen_key
docker compose run --rm web python -c "import secrets;print(secrets.token_urlsafe(48))"
docker compose run --rm web python -m scripts.create_admin --password "mat-khau-cua-ban"

# Điền 3 giá trị vừa sinh vào .env, kèm APP_BASE_URL, X_CLIENT_ID, X_CLIENT_SECRET, X_REDIRECT_URI
docker compose up -d --build
```

Mở `https://x.example.com` và đăng nhập `admin`.

> Với `APP_ENV=production`, cookie phiên có cờ `Secure` nên **phải vào bằng HTTPS** (đặt sau Caddy/nginx). Thử trong LAN bằng `http://` thì đổi `APP_ENV=development` rồi `docker compose up -d`.

### Chạy trực tiếp (Linux ARM64/aarch64, Python 3.12+)

```sh
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt

umask 077
.venv/bin/python -m scripts.bootstrap   # sinh khoá phiên, khoá mã hoá, mật khẩu admin
chmod 600 .env

./start.sh                              # hoặc: HOST=127.0.0.1 PORT=8792 ./start.sh
```

`scripts.bootstrap` in mật khẩu admin một lần — lưu lại rồi đổi bằng `python -m scripts.create_admin`.

## Cấu hình

Mọi biến nằm trong [`.env.example`](.env.example).

| Biến | Ý nghĩa |
| --- | --- |
| `APP_ENV` | `development` (HTTP LAN) hoặc `production` (bắt buộc HTTPS) |
| `APP_BASE_URL` | URL công khai của app, dùng để tạo link OAuth |
| `X_BACKEND` | `api` (mặc định) hoặc `twitter_cli` |
| `X_CLIENT_ID`, `X_CLIENT_SECRET` | OAuth 2.0 confidential client của X |
| `X_REDIRECT_URI` | Phải trùng tuyệt đối callback trong X Developer |
| `COST_WARN_USD` | Ngưỡng cảnh báo chi phí cho một job |
| `LLM_URL`, `LLM_API`, `LLM_MODEL` | Endpoint, khoá, model cho phần AI (tuỳ chọn) |
| `LLM_MAX_TOKENS`, `LLM_REASONING_EFFORT` | Giới hạn đầu ra (mặc định `1024`) và mức suy luận (mặc định `low`) |

Cấu hình AI cũng nhập được ngay trong **Cài đặt**; giá trị trong web được ưu tiên hơn `.env`. `LLM_API` lưu dạng mã hoá AES-256-GCM, giao diện chỉ hiện 4 ký tự cuối.

## Kết nối X

**API chính thức (khuyến nghị)** — tạo app tại [X Developer](https://developer.x.com), bật OAuth 2.0 confidential web client với scope `tweet.read tweet.write users.read offline.access`, rồi điền `X_CLIENT_ID`, `X_CLIENT_SECRET`, `X_REDIRECT_URI` và cấp quyền ở trang **Kết nối**.

**CLI không chính thức (tuỳ chọn)** — dùng [jackwener/twitter-cli](https://github.com/jackwener/twitter-cli): đặt `X_BACKEND=twitter_cli`, `TWITTER_BIN`, `TWITTER_USERNAME` và cookie `auth_token` + `ct0` trong `.env` (`chmod 600`). Cách này dùng API không chính thức: có thể hỏng, bị giới hạn tốc độ hoặc ảnh hưởng tài khoản.

## Xử lý link trong thread

| Chính sách | Hành vi |
| --- | --- |
| `keep` | Giữ link đúng vị trí |
| `strip_params` | Bỏ `utm_*`/`fbclid`/`gclid`, giữ link |
| `first_post` | Dồn mọi link về post đầu, các post sau không còn link |

`first_post` là cách hợp lệ để tránh việc X từ chối reply có link: post gốc được phép chứa link, phần còn lại là reply nên sạch link. App không dùng thủ thuật ngắt link để lọt bộ lọc của nền tảng.

## Lưu ý

- **Chỉ chạy một worker** — đừng chạy `./start.sh` song song với Docker, nếu không job sẽ bị đăng hai lần.
- **Giữ nguyên `ENCRYPTION_KEY`** — đổi khoá là mất khả năng giải mã `LLM_API` và token X đã lưu.
- `docker compose down -v` **xoá sạch dữ liệu**; bình thường chỉ dùng `down`. Sao lưu cả volume `data` và `.env`.
- Trạng thái `UNKNOWN` nghĩa là chưa biết bài đã đăng hay chưa: mở X kiểm tra trước khi đăng lại.
- Chi phí API chỉ là ước tính nội bộ: khoảng **$0.015/post**, **$0.200/post có link** — không phải hoá đơn.
- Nội dung lấy tự động và nội dung AI đều là **bản nháp**: đọc lại trước khi đăng. App không tải media.
- Đọc bài công khai của Facebook là cách không chính thức: Facebook có thể đổi cấu trúc hoặc chặn bất kỳ lúc nào.
- Link không lấy được? Chạy `.venv/bin/python -m scripts.probe_facebook "<link>"` để xem từng đường bị chặn ở đâu.

---

Made with ♥ by [Tony Trần](https://tonytran.id.vn)
