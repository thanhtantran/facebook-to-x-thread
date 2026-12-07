"""Chuỗi giao diện hai ngôn ngữ (vi/en) — nguồn duy nhất.

Module này chỉ là dữ liệu và một hàm dịch thuần tuý: không phụ thuộc FastAPI,
nên cả tầng web (Jinja, JSON cho JavaScript) và tầng chia thread đều dùng được.

Khoá có dạng ``nhom.ten`` và phải có mặt ở **cả hai** ngôn ngữ; test
``tests/test_i18n.py`` quét template để chắc không sót khoá nào.
"""

from __future__ import annotations

LANGS = ("vi", "en")
DEFAULT_LANG = "vi"

VI: dict[str, str] = {
    # ------------------------------------------------------------- thanh điều hướng
    "nav.brand_sub": "thread publisher",
    "nav.compose": "Tạo thread",
    "nav.jobs": "Lịch sử",
    "nav.settings": "Cài đặt",
    "nav.connections": "Kết nối",
    "nav.logout": "Đăng xuất",
    "theme.toggle": "Đổi giao diện sáng/tối",
    "theme.light": "Sáng",
    "theme.dark": "Tối",
    "lang.switch": "English",
    "lang.label": "Đổi ngôn ngữ",
    "footer.made_with": "Made with",
    "footer.by": "by",
    "footer.copyright": "Copyright © 2026",
    # ---------------------------------------------------------------------- chung
    "common.connect_now": "Kết nối ngay",
    "common.unknown": "không rõ",
    "common.yes": "Có",
    "common.no": "Không",
    "common.back_history": "← Lịch sử",
    # --------------------------------------------------------------------- đăng nhập
    "login.title": "Đăng nhập",
    "login.lead": "Ứng dụng một người dùng. Chỉ bạn có mật khẩu.",
    "login.username": "Tên đăng nhập",
    "login.password": "Mật khẩu",
    "login.submit": "Vào",
    "login.hint_before": "Chưa có mật khẩu? Chạy",
    "login.hint_after": "để tạo hash.",
    "login.error.too_many": "Quá nhiều lần thử. Đợi vài phút rồi thử lại.",
    "login.error.bad_credentials": "Sai tên đăng nhập hoặc mật khẩu.",
    # ------------------------------------------------------------------ tạo thread
    "compose.title": "Facebook → X",
    "compose.lead": (
        "Dán nội dung bài viết, xem trước thread, rồi đăng. Việc chia post và đếm "
        "ký tự làm theo đúng quy tắc trọng số của X."
    ),
    "compose.warn.disconnected": "Chưa kết nối tài khoản X.",
    "compose.warn.disconnected_after": "— nếu chưa, job sẽ dừng ở bước đăng.",
    "compose.link.label": "Link bài Facebook",
    "compose.fetch.button": "Lấy nội dung",
    "compose.fetch.hint": (
        "Bấm “Lấy nội dung” để điền ô bên dưới từ bài công khai. Facebook có thể "
        "chặn máy chủ này — khi đó hãy dán tay."
    ),
    "compose.fetch.need_url": "Hãy dán link bài Facebook trước.",
    "compose.fetch.confirm": "Thay nội dung đang có bằng nội dung lấy từ Facebook?",
    "compose.fetch.loading": "Đang lấy nội dung từ Facebook…",
    "compose.fetch.done": "Đã lấy {n} ký tự.",
    "compose.fetch.failed": "Không lấy được nội dung bài viết.",
    "compose.fetch.network": "Không gọi được API lấy nội dung. Kiểm tra kết nối rồi thử lại.",
    "compose.content.label": "Nội dung bài viết",
    "compose.content.placeholder": "Dán toàn bộ nội dung bài Facebook vào đây...",
    "compose.content.hint": (
        "Giữ nguyên tiếng Việt có dấu, emoji, xuống dòng và link. Hệ thống tự chuẩn hoá NFC."
    ),
    "compose.ai.button": "Xử lý bằng AI",
    "compose.ai.busy": "AI đang xử lý…",
    "compose.ai.undo": "Hoàn tác",
    "compose.ai.confirm": "Thay nội dung hiện tại bằng bản AI viết lại?",
    "compose.ai.done": "AI đã viết lại ({n} ký tự · {model}). Đọc lại trước khi đăng.",
    "compose.ai.failed": "AI không xử lý được nội dung này.",
    "compose.ai.network": "Không gọi được API AI. Kiểm tra kết nối rồi thử lại.",
    "compose.ai.empty": "Chưa có nội dung để AI xử lý.",
    "compose.ai.not_ready": "Chưa cấu hình AI — vào Cài đặt để khai báo LLM.",
    "compose.ai.disabled": "Bật AI trong Cài đặt để dùng.",
    "compose.advanced": "Tuỳ chọn nâng cao",
    "compose.numbering": "Đánh số",
    "compose.numbering.suffix": "cuối mỗi post",
    "compose.numbering.hint": "Hậu tố được tính trong giới hạn 280 ký tự.",
    "compose.maxchars.label": "Giới hạn ký tự",
    "compose.linkpolicy.label": "Xử lý link",
    "compose.linkpolicy.keep": "Giữ nguyên",
    "compose.linkpolicy.strip": "Bỏ utm_/fbclid",
    "compose.linkpolicy.first": "Dồn link về post đầu",
    "compose.ai.mode": "Đầu ra",
    "compose.ai.mode.thread": "Thread nhiều post",
    "compose.ai.mode.single": "Một post ngắn",
    "compose.linkpolicy.hint": "Post có link bị tính $0.200 thay vì $0.015.",
    "compose.force": "Đăng lại dù nội dung này đã đăng trước đó",
    "compose.force.hint": "Chỉ dùng khi bạn thật sự muốn đăng lần hai.",
    "compose.publish_now": "Đăng ngay sau khi kiểm tra",
    "compose.publish_now.hint": "Bỏ chọn để giữ job ở trạng thái chờ, tự bấm đăng sau.",
    "compose.submit.publish": "Tạo job & đăng lên X",
    "compose.submit.hold": "Tạo job (giữ lại, chưa đăng)",
    "compose.submit.busy": "Đang tạo...",
    "compose.need_connection_before": "Cần",
    "compose.need_connection_link": "kết nối X",
    "compose.need_connection_after": "trước khi đăng.",
    "compose.preview.title": "Xem trước",
    "compose.preview.empty_title": "Chưa có nội dung",
    "compose.preview.empty_body": "Dán nội dung bài viết để xem trước.",
    "compose.preview.error": "Không chia được nội dung này",
    "compose.preview.network": "Không gọi được API xem trước",
    "compose.preview.meta": "{n} post · ~${cost}",
    "compose.preview.meta_cli": "{n} post · CLI: phí API không áp dụng",
    "compose.post_label": "Post {i}/{n}",
    "compose.char_count": "{n} ký tự",
    "compose.has_url": " · có link",
    # ------------------------------------------------------------------ trạng thái
    "status.PENDING": "Chờ đăng",
    "status.PUBLISHING": "Đang đăng",
    "status.COMPLETED": "Hoàn tất",
    "status.PARTIAL": "Đăng dở",
    "status.FAILED": "Thất bại",
    "status.CANCELLED": "Đã huỷ",
    "status.UNKNOWN": "Chưa rõ kết quả",
    "post_status.PENDING": "Chờ",
    "post_status.PUBLISHING": "Đang gửi",
    "post_status.PUBLISHED": "Đã đăng",
    "post_status.FAILED": "Lỗi",
    "post_status.UNKNOWN": "Chưa rõ",
    # -------------------------------------------------------------------- lịch sử
    "jobs.title": "Lịch sử",
    "jobs.lead": "Tất cả job đã tạo, mới nhất trước.",
    "jobs.new": "Tạo thread mới",
    "jobs.empty_title": "Chưa có job nào",
    "jobs.empty_action": "Tạo thread đầu tiên",
    "jobs.th_job": "Job",
    "jobs.th_status": "Trạng thái",
    "jobs.th_posts": "Post",
    "jobs.th_cost": "Chi phí",
    "jobs.th_created": "Tạo lúc",
    "jobs.manual": "dán tay",
    "jobs.held": "giữ lại",
    "jobs.retry_queued": "Đã đưa job trở lại hàng đợi",
    "jobs.publish_soon": "Worker sẽ đăng ngay khi rảnh",
    "jobs.cancelled": "Đã huỷ",
    "jobs.state": "Job đang ở trạng thái {status}",
    # ------------------------------------------------------------------ chi tiết job
    "job.created": "Tạo lúc",
    "job.source": "nguồn",
    "job.source_manual": "nguồn dán tay",
    "job.unknown_title": "Chưa xác định được kết quả.",
    "job.unknown_body": (
        "Post cuối cùng có thể đã được đăng nhưng hệ thống không nhận được id. "
        "Mở X kiểm tra; nếu chưa có, bấm Tiếp tục — hệ thống sẽ đối soát lại trước khi đăng."
    ),
    "job.partial_title": "Đăng dở.",
    "job.partial_body": (
        "Bấm Tiếp tục để đăng phần còn lại — các post đã đăng sẽ không bị đăng lại."
    ),
    "job.stat_published": "Đã đăng",
    "job.stat_estimated": "Chi phí ước tính",
    "job.stat_actual": "Chi phí thực",
    "job.stat_limit": "Giới hạn",
    "job.stat_numbering": "Đánh số",
    "job.publish_now": "Đăng ngay",
    "job.retry": "Tiếp tục",
    "job.cancel": "Huỷ",
    "job.posts_title": "Các post",
    "job.char_suffix": "ký tự",
    "job.view_on_x": "Xem trên X ↗",
    "job.retry_count": "Số lần thử: {n}",
    # -------------------------------------------------------------------- cài đặt
    "settings.title": "Cài đặt",
    "settings.lead": "Áp dụng cho các job tạo mới. Job đã tạo giữ nguyên cấu hình lúc tạo.",
    "settings.numbering": "Đánh số",
    "settings.numbering.code": "i/n",
    "settings.numbering.suffix": "cuối mỗi post",
    "settings.numbering.hint": (
        "Hậu tố nằm trong giới hạn ký tự, nên nội dung mỗi post ngắn lại 4–8 ký tự."
    ),
    "settings.auto_publish": "Mặc định đăng ngay khi tạo job",
    "settings.auto_publish.hint": (
        "Chỉ là giá trị mặc định của ô chọn trên trang tạo thread; bạn vẫn đổi được từng lần."
    ),
    "settings.maxchars": "Giới hạn ký tự mỗi post",
    "settings.maxchars.hint": "280 là giới hạn chuẩn của X.",
    "settings.retry": "Số lần thử lại",
    "settings.retry.hint": "Áp dụng cho lỗi tạm thời (5xx, 429).",
    "settings.link_policy": "Xử lý link",
    "settings.link_keep": "Giữ nguyên",
    "settings.link_strip": "Bỏ utm_/fbclid/gclid",
    "settings.link_first": "Dồn link về post đầu",
    "settings.cost_warn": "Ngưỡng cảnh báo chi phí (USD)",
    "settings.cost_warn.hint": "Cảnh báo khi một job vượt mức này.",
    "settings.cost_note_before": "Post chứa link bị X tính",
    "settings.cost_note_after": "thay vì $0.015. Một thread 5 post có 1 link ≈",
    "settings.save": "Lưu cài đặt",
    "settings.saved": "Đã lưu",
    "settings.err.maxchars": "Giới hạn ký tự phải trong khoảng 50–25000",
    # ------------------------------------------------------------------------ AI
    "ai.section": "AI xử lý nội dung",
    "ai.lead": (
        "Kết nối một endpoint tương thích OpenAI (OpenAI, Groq, Together, Ollama, "
        "LM Studio, vLLM…) để viết lại bài Facebook thành nội dung hợp với X. "
        "Khoá API được mã hoá AES-256-GCM trước khi lưu."
    ),
    "ai.enabled": "Bật AI trên trang tạo thread",
    "ai.enabled.hint": "Khi tắt, nút “Xử lý bằng AI” bị vô hiệu.",
    "ai.url.label": "LLM_URL",
    "ai.url.hint": (
        "Địa chỉ gốc hoặc endpoint đầy đủ. Ví dụ https://api.openai.com/v1, "
        "http://127.0.0.1:11434/v1, http://192.168.88.5:1234/v1"
    ),
    "ai.key.label": "LLM_API",
    "ai.key.hint": (
        "Khoá API. Để trống để giữ giá trị đã lưu; máy chủ nội bộ thường không cần khoá."
    ),
    "ai.key.saved": "Đã lưu: ••••••••{last4}",
    "ai.key.clear": "Xoá khoá đã lưu",
    "ai.model.label": "LLM_MODEL",
    "ai.model.hint": "Tên model, ví dụ gpt-4o-mini, llama3.1:8b, qwen2.5:7b.",
    "ai.max_tokens.label": "LLM_MAX_TOKENS",
    "ai.max_tokens.hint": (
        "Số token tối đa cho một lần viết lại (16–8192). Mặc định 1024; để trống thì "
        "lấy từ .env hoặc mặc định."
    ),
    "ai.reasoning.label": "LLM_REASONING_EFFORT",
    "ai.reasoning.hint": (
        "Mức suy luận: minimal, low, medium, high. Mặc định low — nhanh và rẻ hơn."
    ),
    "ai.reasoning.inherit": "Theo .env / mặc định ({value})",
    "ai.test": "Kiểm tra kết nối",
    "ai.testing": "Đang kiểm tra…",
    "ai.test_ok": "Kết nối OK · model {model} · {ms} ms",
    "ai.test_fail": "Không kết nối được: {detail}",
    "ai.not_ready": "Chưa cấu hình AI",
    "ai.err.incomplete": "Bật AI cần đủ LLM_URL và LLM_MODEL",
    "ai.err.url": "LLM_URL phải bắt đầu bằng http:// hoặc https://",
    "ai.err.empty": "AI trả về nội dung rỗng — thử model khác",
    "ai.err.bad_format": "AI trả về không đúng định dạng — thử lại hoặc đổi model",
    "ai.err.timeout": "AI phản hồi quá lâu — thử lại hoặc tăng thời gian chờ",
    "ai.err.truncated": (
        "AI bị cắt vì chạm giới hạn {n} token — rút ngắn bài hoặc tăng max_tokens"
    ),
    "ai.err.http": "AI trả về mã lỗi {status}: {detail}",
    "ai.err.unreachable": "Không kết nối được tới LLM_URL",
    "ai.err.no_config": "Chưa cấu hình LLM trong Cài đặt",
    "ai.warn.rewritten": "Nội dung do AI viết lại — đọc lại trước khi đăng.",
    "ai.warn.condensed": (
        "Bài dài đã được tóm tắt qua {n} bước trước khi viết lại — đọc kỹ lại giúp mình."
    ),
    "ai.warn.single_over": (
        "AI trả về {n} ký tự, vượt {limit} của một post — sẽ bị chia thành nhiều post."
    ),
    "ai.err.mode": "Chế độ AI không hợp lệ: {value}",
    "ai.err.max_tokens": "LLM_MAX_TOKENS phải trong khoảng 16–8192",
    "ai.err.reasoning": (
        "LLM_REASONING_EFFORT phải là minimal, low, medium hoặc high"
    ),
    "ai.err.key": "Không giải mã được LLM_API — kiểm tra ENCRYPTION_KEY có bị đổi không",
    "ai.err.too_long": "Bài quá dài để AI xử lý ({n} ký tự, tối đa {limit}) — hãy rút gọn trước",
    # ------------------------------------------------------------------- kết nối X
    "connections.title": "Kết nối X",
    "connections.backend_label": "Backend:",
    "connections.backend_hint": "đổi X_BACKEND và khởi động lại web + worker",
    "connections.cli_ready": "Đã cấu hình CLI",
    "connections.cli_missing": "CLI chưa sẵn sàng",
    "connections.cli_account": "Tài khoản khai báo:",
    "connections.cli_account_none": "chưa đặt",
    "connections.cli_unverified": "chưa xác minh danh tính/cookie.",
    "connections.cli_cookie_note": (
        "Cookie quyết định tài khoản thực sự đăng bài. Không dùng OAuth hoặc tài khoản API đã lưu."
    ),
    "connections.cli_env": (
        "Thiết lập TWITTER_BIN, TWITTER_USERNAME, TWITTER_AUTH_TOKEN và TWITTER_CT0 "
        "trong môi trường riêng. Không hiển thị cookie. Muốn ngắt kết nối: xoá cookie "
        "khỏi môi trường và khởi động lại cả hai tiến trình."
    ),
    "connections.cli_unofficial": (
        "API không chính thức, có thể bị chặn. UNKNOWN cần kiểm tra thủ công; không tự "
        "đăng lại. Chi phí API chính thức không áp dụng; số 0 trong lịch sử không phải "
        "cam kết miễn phí."
    ),
    "connections.oauth_lead": (
        "Ứng dụng đăng bài bằng OAuth 2.0 (Authorization Code + PKCE) với quyền"
    ),
    "connections.not_configured": "Chưa cấu hình",
    "connections.not_configured_mid": "trong",
    "connections.not_configured_after": (
        "Tạo app tại developer.x.com, đặt callback URL trùng với X_REDIRECT_URI."
    ),
    "connections.account_title": "Tài khoản đã kết nối",
    "connections.account_id": "ID:",
    "connections.account_scopes": "Quyền",
    "connections.account_expires": "Hết hạn token",
    "connections.account_reconnect": "Kết nối lại",
    "connections.account_disconnect": "Ngắt kết nối",
    "connections.empty_title": "Chưa kết nối",
    "connections.empty_body": (
        "Bấm nút bên dưới để mở trang uỷ quyền của X. Sau khi đồng ý, bạn được đưa về đây."
    ),
    "connections.connect": "Kết nối tài khoản X",
    "connections.storage_title": "Token được lưu thế nào",
    "connections.storage_1": "Access token và refresh token mã hoá AES-256-GCM bằng",
    "connections.storage_2": "Không ghi token vào log; log được lọc tự động.",
    "connections.storage_3": (
        "Token hết hạn được refresh trước khi publish; refresh lỗi thì job dừng, "
        "không đăng dở dang thêm."
    ),
    "connections.storage_4": "Ngắt kết nối sẽ xoá token khỏi database.",
    "connections.connected": "Đã kết nối tài khoản X",
    "connections.disconnected": "Đã ngắt kết nối",
    "connections.err.oauth_api_only": "OAuth chỉ dùng cho backend api",
    "connections.err.client_id": "Chưa cấu hình X_CLIENT_ID trong .env",
    "connections.err.denied": "X từ chối uỷ quyền: {error}",
    "connections.err.session": "Phiên uỷ quyền không hợp lệ, thử lại",
    "connections.err.token": "Không lấy được token: {detail}",
    "connections.err.cli_cookie": "Xoá cookie CLI trong môi trường rồi khởi động lại",
    # ------------------------------------------------------ cảnh báo tầng chia thread
    "split.warn.links": "{n} post chứa link: mỗi post như vậy tốn $0.200 thay vì $0.015",
    "split.warn.links_first_post": (
        "Đã dồn {n} link về post đầu; các post sau không còn link nên không bị X từ chối."
    ),
    "split.warn.cost": "Chi phí ước tính ${cost} vượt ngưỡng ${limit}",
    "split.warn.too_long": "Thread rất dài ({n} post) — nên cân nhắc rút gọn nội dung",
    "split.error.empty": "Nội dung trống",
    "split.error.link_policy": "link_policy không hợp lệ: {value}",
}

EN: dict[str, str] = {
    "nav.brand_sub": "thread publisher",
    "nav.compose": "Compose",
    "nav.jobs": "History",
    "nav.settings": "Settings",
    "nav.connections": "Connections",
    "nav.logout": "Log out",
    "theme.toggle": "Switch light/dark theme",
    "theme.light": "Light",
    "theme.dark": "Dark",
    "lang.switch": "Tiếng Việt",
    "lang.label": "Change language",
    "footer.made_with": "Made with",
    "footer.by": "by",
    "footer.copyright": "Copyright © 2026",
    "common.connect_now": "Connect now",
    "common.unknown": "unknown",
    "common.yes": "Yes",
    "common.no": "No",
    "common.back_history": "← History",
    "login.title": "Sign in",
    "login.lead": "Single-user app. Only you hold the password.",
    "login.username": "Username",
    "login.password": "Password",
    "login.submit": "Sign in",
    "login.hint_before": "No password yet? Run",
    "login.hint_after": "to create a hash.",
    "login.error.too_many": "Too many attempts. Wait a few minutes and try again.",
    "login.error.bad_credentials": "Wrong username or password.",
    "compose.title": "Facebook → X",
    "compose.lead": (
        "Paste the post, preview the thread, then publish. Splitting and character "
        "counting follow X's weighted-length rules exactly."
    ),
    "compose.warn.disconnected": "No X account connected.",
    "compose.warn.disconnected_after": "— without one the job stops at the publishing step.",
    "compose.link.label": "Facebook post link",
    "compose.fetch.button": "Fetch content",
    "compose.fetch.hint": (
        "Press “Fetch content” to fill the box below from a public post. Facebook may "
        "block this server — in that case paste the text manually."
    ),
    "compose.fetch.need_url": "Paste the Facebook link first.",
    "compose.fetch.confirm": "Replace the current text with the content fetched from Facebook?",
    "compose.fetch.loading": "Fetching from Facebook…",
    "compose.fetch.done": "Fetched {n} characters.",
    "compose.fetch.failed": "Could not fetch this post.",
    "compose.fetch.network": "Could not reach the fetch API. Check the connection and retry.",
    "compose.content.label": "Post content",
    "compose.content.placeholder": "Paste the whole Facebook post here...",
    "compose.content.hint": (
        "Vietnamese diacritics, emoji, line breaks and links are preserved. "
        "NFC normalisation is automatic."
    ),
    "compose.ai.button": "Polish with AI",
    "compose.ai.busy": "AI is working…",
    "compose.ai.undo": "Undo",
    "compose.ai.confirm": "Replace the current text with the AI version?",
    "compose.ai.done": "AI rewrote it ({n} characters · {model}). Read it before publishing.",
    "compose.ai.failed": "AI could not process this content.",
    "compose.ai.network": "Could not reach the AI API. Check the connection and retry.",
    "compose.ai.empty": "Nothing for the AI to work on yet.",
    "compose.ai.not_ready": "AI is not configured — declare the LLM in Settings.",
    "compose.ai.disabled": "Enable AI in Settings to use this.",
    "compose.advanced": "Advanced options",
    "compose.numbering": "Number posts",
    "compose.numbering.suffix": "at the end of each post",
    "compose.numbering.hint": "The suffix counts towards the 280-character limit.",
    "compose.maxchars.label": "Character limit",
    "compose.linkpolicy.label": "Link handling",
    "compose.linkpolicy.keep": "Keep as is",
    "compose.linkpolicy.strip": "Strip utm_/fbclid",
    "compose.linkpolicy.first": "Move links to the first post",
    "compose.ai.mode": "Output",
    "compose.ai.mode.thread": "Thread of posts",
    "compose.ai.mode.single": "One short post",
    "compose.linkpolicy.hint": "A post with a link costs $0.200 instead of $0.015.",
    "compose.force": "Repost even though this content was published before",
    "compose.force.hint": "Only use it when you really want a second post.",
    "compose.publish_now": "Publish right after validation",
    "compose.publish_now.hint": "Uncheck to keep the job on hold and publish it yourself later.",
    "compose.submit.publish": "Create job & post to X",
    "compose.submit.hold": "Create job (hold, do not post)",
    "compose.submit.busy": "Creating...",
    "compose.need_connection_before": "You need to",
    "compose.need_connection_link": "connect X",
    "compose.need_connection_after": "before publishing.",
    "compose.preview.title": "Preview",
    "compose.preview.empty_title": "Nothing yet",
    "compose.preview.empty_body": "Paste the post to preview it.",
    "compose.preview.error": "Could not split this content",
    "compose.preview.network": "Could not reach the preview API",
    "compose.preview.meta": "{n} posts · ~${cost}",
    "compose.preview.meta_cli": "{n} posts · CLI: no API cost",
    "compose.post_label": "Post {i}/{n}",
    "compose.char_count": "{n} chars",
    "compose.has_url": " · has link",
    "status.PENDING": "Queued",
    "status.PUBLISHING": "Publishing",
    "status.COMPLETED": "Completed",
    "status.PARTIAL": "Partially posted",
    "status.FAILED": "Failed",
    "status.CANCELLED": "Cancelled",
    "status.UNKNOWN": "Unknown result",
    "post_status.PENDING": "Queued",
    "post_status.PUBLISHING": "Sending",
    "post_status.PUBLISHED": "Posted",
    "post_status.FAILED": "Error",
    "post_status.UNKNOWN": "Unknown",
    "jobs.title": "History",
    "jobs.lead": "Every job created, newest first.",
    "jobs.new": "New thread",
    "jobs.empty_title": "No jobs yet",
    "jobs.empty_action": "Create your first thread",
    "jobs.th_job": "Job",
    "jobs.th_status": "Status",
    "jobs.th_posts": "Posts",
    "jobs.th_cost": "Cost",
    "jobs.th_created": "Created",
    "jobs.manual": "pasted manually",
    "jobs.held": "on hold",
    "jobs.retry_queued": "Job queued again",
    "jobs.publish_soon": "The worker will post as soon as it is free",
    "jobs.cancelled": "Cancelled",
    "jobs.state": "Job is in state {status}",
    "job.created": "Created",
    "job.source": "source",
    "job.source_manual": "pasted manually",
    "job.unknown_title": "Result not confirmed.",
    "job.unknown_body": (
        "The last post may have been published but no id came back. Check X; if it is "
        "missing, press Continue — the system reconciles before posting."
    ),
    "job.partial_title": "Partially posted.",
    "job.partial_body": (
        "Press Continue to post the rest — already published posts are not "
        "repeated."
    ),
    "job.stat_published": "Posted",
    "job.stat_estimated": "Estimated cost",
    "job.stat_actual": "Actual cost",
    "job.stat_limit": "Limit",
    "job.stat_numbering": "Numbering",
    "job.publish_now": "Publish now",
    "job.retry": "Continue",
    "job.cancel": "Cancel",
    "job.posts_title": "Posts",
    "job.char_suffix": "chars",
    "job.view_on_x": "View on X ↗",
    "job.retry_count": "Attempts: {n}",
    "settings.title": "Settings",
    "settings.lead": "Applies to new jobs. Existing jobs keep the config they were created with.",
    "settings.numbering": "Number",
    "settings.numbering.code": "i/n",
    "settings.numbering.suffix": "at the end of each post",
    "settings.numbering.hint": (
        "The suffix sits inside the character limit, so each post gets 4–8 characters shorter."
    ),
    "settings.auto_publish": "Publish immediately by default",
    "settings.auto_publish.hint": (
        "Only the default of the checkbox on the compose page; you can change it every time."
    ),
    "settings.maxchars": "Characters per post",
    "settings.maxchars.hint": "280 is X's standard limit.",
    "settings.retry": "Retry count",
    "settings.retry.hint": "Applies to transient failures (5xx, 429).",
    "settings.link_policy": "Link handling",
    "settings.link_keep": "Keep as is",
    "settings.link_strip": "Strip utm_/fbclid/gclid",
    "settings.link_first": "Move links to the first post",
    "settings.cost_warn": "Cost warning threshold (USD)",
    "settings.cost_warn.hint": "Warn when a single job exceeds this amount.",
    "settings.cost_note_before": "A post containing a link is billed at",
    "settings.cost_note_after": "instead of $0.015. A 5-post thread with one link ≈",
    "settings.save": "Save settings",
    "settings.saved": "Saved",
    "settings.err.maxchars": "The character limit must be between 50 and 25000",
    "ai.section": "AI rewriting",
    "ai.lead": (
        "Connect an OpenAI-compatible endpoint (OpenAI, Groq, Together, Ollama, LM Studio, "
        "vLLM…) to turn a Facebook post into X-ready text. The API key is encrypted with "
        "AES-256-GCM before it is stored."
    ),
    "ai.enabled": "Enable AI on the compose page",
    "ai.enabled.hint": "When off, the “Polish with AI” button is disabled.",
    "ai.url.label": "LLM_URL",
    "ai.url.hint": (
        "Base URL or full endpoint. For example https://api.openai.com/v1, "
        "http://127.0.0.1:11434/v1, http://192.168.88.5:1234/v1"
    ),
    "ai.key.label": "LLM_API",
    "ai.key.hint": (
        "API key. Leave blank to keep the stored value; local servers often need none."
    ),
    "ai.key.saved": "Stored: ••••••••{last4}",
    "ai.key.clear": "Delete the stored key",
    "ai.model.label": "LLM_MODEL",
    "ai.model.hint": "Model name, e.g. gpt-4o-mini, llama3.1:8b, qwen2.5:7b.",
    "ai.max_tokens.label": "LLM_MAX_TOKENS",
    "ai.max_tokens.hint": (
        "Maximum tokens per rewrite (16–8192). Default 1024; leave blank to use .env "
        "or the built-in default."
    ),
    "ai.reasoning.label": "LLM_REASONING_EFFORT",
    "ai.reasoning.hint": (
        "Reasoning level: minimal, low, medium, high. Default low — faster and cheaper."
    ),
    "ai.reasoning.inherit": "Use .env / default ({value})",
    "ai.test": "Test connection",
    "ai.testing": "Testing…",
    "ai.test_ok": "Connection OK · model {model} · {ms} ms",
    "ai.test_fail": "Could not connect: {detail}",
    "ai.not_ready": "AI is not configured",
    "ai.err.incomplete": "Enabling AI requires both LLM_URL and LLM_MODEL",
    "ai.err.url": "LLM_URL must start with http:// or https://",
    "ai.err.empty": "The AI returned empty content — try another model",
    "ai.err.bad_format": "The AI returned an unexpected format — retry or switch model",
    "ai.err.truncated": (
        "The AI reply hit the {n}-token limit — shorten the post or raise max_tokens"
    ),
    "ai.err.timeout": "The AI took too long — retry or raise the timeout",
    "ai.err.http": "The AI returned status {status}: {detail}",
    "ai.err.unreachable": "Could not reach LLM_URL",
    "ai.err.no_config": "The LLM is not configured in Settings",
    "ai.warn.rewritten": "Rewritten by AI — read it before publishing.",
    "ai.warn.condensed": (
        "The long post was condensed in {n} steps first — please read it carefully."
    ),
    "ai.warn.single_over": (
        "The AI returned {n} characters, over the {limit} of one post — it will be split."
    ),
    "ai.err.mode": "Invalid AI mode: {value}",
    "ai.err.max_tokens": "LLM_MAX_TOKENS must be between 16 and 8192",
    "ai.err.reasoning": (
        "LLM_REASONING_EFFORT must be minimal, low, medium or high"
    ),
    "ai.err.key": "Could not decrypt LLM_API — check whether ENCRYPTION_KEY changed",
    "ai.err.too_long": (
        "The post is too long for the AI ({n} characters, max {limit}) — trim it "
        "first"
    ),
    "connections.title": "Connect X",
    "connections.backend_label": "Backend:",
    "connections.backend_hint": "change X_BACKEND and restart web + worker",
    "connections.cli_ready": "CLI configured",
    "connections.cli_missing": "CLI not ready",
    "connections.cli_account": "Declared account:",
    "connections.cli_account_none": "not set",
    "connections.cli_unverified": "identity/cookies not verified.",
    "connections.cli_cookie_note": (
        "The cookies decide which account actually posts. Stored OAuth/API accounts are unused."
    ),
    "connections.cli_env": (
        "Set TWITTER_BIN, TWITTER_USERNAME, TWITTER_AUTH_TOKEN and TWITTER_CT0 in a private "
        "environment. Cookies are never shown. To disconnect, remove the cookies from the "
        "environment and restart both processes."
    ),
    "connections.cli_unofficial": (
        "Unofficial API: it can get blocked. UNKNOWN needs a manual check; the app never "
        "reposts on its own. Official API pricing does not apply; the zeros in history are "
        "not a promise of free posting."
    ),
    "connections.oauth_lead": (
        "The app publishes with OAuth 2.0 (Authorization Code + PKCE) and the scope"
    ),
    "connections.not_configured": "Not configured:",
    "connections.not_configured_mid": "in",
    "connections.not_configured_after": (
        "Create an app at developer.x.com and set the callback URL to X_REDIRECT_URI."
    ),
    "connections.account_title": "Connected account",
    "connections.account_id": "ID:",
    "connections.account_scopes": "Scopes",
    "connections.account_expires": "Token expires",
    "connections.account_reconnect": "Reconnect",
    "connections.account_disconnect": "Disconnect",
    "connections.empty_title": "Not connected",
    "connections.empty_body": (
        "Press the button below to open X's authorisation page. You come back here afterwards."
    ),
    "connections.connect": "Connect an X account",
    "connections.storage_title": "How tokens are stored",
    "connections.storage_1": "Access and refresh tokens are encrypted with AES-256-GCM using",
    "connections.storage_2": "Tokens never reach the logs; logging filters them out.",
    "connections.storage_3": (
        "Expired tokens are refreshed before publishing; a failed refresh stops the job "
        "instead of posting halfway."
    ),
    "connections.storage_4": "Disconnecting deletes the tokens from the database.",
    "connections.connected": "X account connected",
    "connections.disconnected": "Disconnected",
    "connections.err.oauth_api_only": "OAuth only works with the api backend",
    "connections.err.client_id": "X_CLIENT_ID is not set in .env",
    "connections.err.denied": "X refused the authorisation: {error}",
    "connections.err.session": "Invalid authorisation session, try again",
    "connections.err.token": "Could not obtain a token: {detail}",
    "connections.err.cli_cookie": "Remove the CLI cookies from the environment and restart",
    "split.warn.links": "{n} post(s) contain a link: each costs $0.200 instead of $0.015",
    "split.warn.links_first_post": (
        "Moved {n} link(s) to the first post; later posts carry none, so X will not reject them."
    ),
    "split.warn.cost": "Estimated cost ${cost} exceeds the ${limit} threshold",
    "split.warn.too_long": "Very long thread ({n} posts) — consider trimming the content",
    "split.error.empty": "Content is empty",
    "split.error.link_policy": "Invalid link_policy: {value}",
}

TRANSLATIONS: dict[str, dict[str, str]] = {"vi": VI, "en": EN}


def normalise_lang(value: str | None) -> str:
    """Trả mã ngôn ngữ hợp lệ, mặc định ``vi``."""

    candidate = (value or "").strip().lower().replace("_", "-")
    if not candidate:
        return DEFAULT_LANG
    primary = candidate.split("-")[0]
    return primary if primary in LANGS else DEFAULT_LANG


def _format(template: str, params: dict[str, object]) -> str:
    if not params:
        return template
    try:
        return template.format(**params)
    except (KeyError, IndexError, ValueError):
        # Giữ nguyên mẫu thay vì làm vỡ giao diện khi thiếu tham số.
        return template


def translate(lang: str, key: str, **params: object) -> str:
    """Dịch ``key`` sang ``lang``, rơi về tiếng Việt rồi về chính khoá."""

    code = normalise_lang(lang)
    template = TRANSLATIONS[code].get(key)
    if template is None:
        template = VI.get(key, key)
    return _format(template, params)


def messages(lang: str) -> dict[str, str]:
    """Toàn bộ chuỗi của một ngôn ngữ, đã điền sẵn phần tĩnh — dùng cho JavaScript."""

    code = normalise_lang(lang)
    return dict(TRANSLATIONS[code])


def missing_keys() -> list[str]:
    """Khoá thiếu ở một trong hai ngôn ngữ (rỗng là đủ)."""

    return sorted(set(VI) ^ set(EN))
