# Facebook → X Thread Publisher

[Tiếng Việt](README.md) · English

Paste Facebook text → preview a thread within X's weighted 280-character limit → publish sequential replies → review history. Designed for one user and one X account.

## Installation

Linux ARM64/aarch64 (Orange Pi), Python 3.12+ and [uv](https://docs.astral.sh/uv/getting-started/installation/). Run from the repository directory; reuse an existing `.venv` rather than recreating it.

```sh
uv python install 3.12
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
# First installation only, before .env exists:
umask 077
.venv/bin/python -m scripts.bootstrap
chmod 600 .env
```

Bootstrap generates session/encryption keys and an admin password (shown once in your private terminal). Keep `.env` and the password out of Git/chat. See [`.env.example`](.env.example) for options.

```env
APP_ENV=development
APP_BASE_URL=http://192.168.88.3:8792
X_BACKEND=api
AUTO_PUBLISH=false
WORKER_INLINE=false
```

Keep the generated `APP_SECRET_KEY`, `ENCRYPTION_KEY` and `ADMIN_PASSWORD_HASH`. Start one instance with one command (do not run another worker separately):

```sh
./start.sh
# Optional, local access only:
# HOST=127.0.0.1 PORT=8792 ./start.sh
```

Open http://192.168.88.3:8792 and sign in as `admin`. The script uses `.venv`, changes to the repository directory, and disables the inline worker to avoid duplicates; the app loads `.env` itself. **Ctrl+C stops both web and worker**; if either exits, the other is stopped too. Run the command again after editing `.env`. There is no automatic startup on reboot or automatic restart.

Defaults are `HOST=192.168.88.3`, `PORT=8792`; that IP must exist on this machine. Set `APP_BASE_URL` to the actual access URL and update the X callback accordingly. LAN HTTP is only for trusted networks with `APP_ENV=development`: passwords/cookies are not encrypted in transit. `HOST=0.0.0.0` listens on every interface, not an access URL; restrict it with a firewall and do not expose the port to the Internet. For remote access use an SSH tunnel or HTTPS reverse proxy; production requires HTTPS and `APP_ENV=production`.

## Choose an X connection

### Official API (default)

Create an app in [X Developer](https://developer.x.com), enabling an OAuth 2.0 confidential web client with scopes `tweet.read tweet.write users.read offline.access`. Write permission and API access/credits are required.

```env
X_BACKEND=api
X_CLIENT_ID=your_client_id
X_CLIENT_SECRET=replace_locally
X_REDIRECT_URI=http://192.168.88.3:8792/x/callback
```

The callback registered in X Developer must exactly match `X_REDIRECT_URI`. Restart web and worker, then authorize through **Connections** (Kết nối).

### Unofficial CLI (optional)

Use [jackwener/twitter-cli](https://github.com/jackwener/twitter-cli), not `bird`. If absent, install with `uv tool install twitter-cli`; otherwise reuse the installed version without upgrading or modifying shared configuration. Find its path with `command -v twitter` (a trusted Python entrypoint, not a shell wrapper).

In your own browser signed into the intended X account: open `https://x.com` → DevTools (F12) → **Application / Storage → Cookies → https://x.com**. Copy `auth_token` and `ct0` directly into the machine's `.env`; **never share cookies through chat, screenshots or Git**.

```env
X_BACKEND=twitter_cli
TWITTER_BIN=/absolute/path/to/twitter
TWITTER_USERNAME=your_handle
TWITTER_AUTH_TOKEN=replace_locally
TWITTER_CT0=replace_locally
```

Omit `@` from the handle; cookies determine the actual account. “Configured” does not verify cookies/handle. No automatic browser or Agent Reach cookie discovery. Cookies grant account access and are plaintext in `.env`: use `chmod 600 .env` and revoke exposed sessions. **Restart both web and worker** after editing `.env`.

## Fetch content from a Facebook link

Paste a **public** post link into “Link bài Facebook” and press **Lấy nội dung** — or just paste the link while the content box is empty and the app fetches it. Posts are read in order:

1. `www.facebook.com/<post>?_fb_noscript=1` — the no-JavaScript page. For a public post Facebook may still show a login wall, but the **post data sits in the page's bootstrap JSON** (`<script type="application/json">`), so the **full** text is still recovered, including long multi-paragraph posts. This is the primary route.
2. `plugins/post.php` (embed) — stable but Facebook **truncates** long posts and appends “See more”; used only when route 1 fails, with a warning in the status box.
3. `mbasic.facebook.com` and the regular page — last resort.

The app **identifies itself** as `compatible; facebook-to-x-thread/0.1` instead of impersonating a browser: Facebook answers **HTTP 400** to a request that claims to be Chrome without the matching headers, so an honest UA plus `Accept: text/html` is both correct and reliable.

No login and no account cookies: the app sends no cookies at all.

- Facebook hosts only; no other host is fetched and redirects leaving `facebook.com` are refused.
- 15 s per request, 25 s total per fetch; the same link is cached for 10 minutes.
- The extracted text only fills the editor for review; the source record stores `fetch_method` and `is_manual=false`.
- Group posts, video/reel, private posts, or a blocked server IP produce a clear error asking you to paste manually — the app never guesses content.

If it still fails, diagnose on that machine:

```bash
.venv/bin/python -m scripts.probe_facebook "https://www.facebook.com/.../posts/..."
```

The script prints the HTTP status, byte count, extraction source (HTML or JSON) and text length per route (never cookies).

Reading public posts is unofficial: Facebook can change the markup or block at any time. An Orange Pi on a residential connection is more likely to succeed than a datacenter IP, but this was not verified in the development environment.

## Theme and language

- The **moon / sun** button in the top bar switches **light / dark**. The choice is stored in a cookie and `localStorage` and applied before first paint, so there is no white flash; without JavaScript you can still use `/theme/dark` or `/theme/light`.
- The **English / Tiếng Việt** button switches the interface language with the `lang` cookie; rendering happens on the server, so every page — error messages included — stays consistent and flicker-free. On a first visit the app follows the browser's `Accept-Language`, defaulting to Vietnamese.
- Footer: “Made with ♥ by [Tony Trần](https://tonytran.id.vn)” and Copyright © 2026.

## AI rewriting (optional)

Enable it in **Settings → AI rewriting**. The five fields follow the OpenAI layout:

| Field | Meaning | Default |
| --- | --- | --- |
| `LLM_URL` | Base URL or full endpoint | — |
| `LLM_API` | API key (Bearer) | blank when a local server needs none |
| `LLM_MODEL` | Model name: `gpt-4o-mini`, `llama3.1:8b`, `qwen2.5:7b` | — |
| `LLM_MAX_TOKENS` | Maximum tokens per rewrite (16–8192) | `512` |
| `LLM_REASONING_EFFORT` | Reasoning level: `minimal` / `low` / `medium` / `high` | `low` |

### Two sources, one precedence order

You can fill the same config on the web or in `.env` — there are **no competing sources of truth** because the order is always:

1. Values saved in **Settings** (the `settings` table).
2. Environment / `.env`: `LLM_URL`, `LLM_API`, `LLM_MODEL`, `LLM_MAX_TOKENS`, `LLM_REASONING_EFFORT`.
3. Code defaults: `max_tokens = 512`, `reasoning_effort = low`.

A field left blank on the web falls back to `.env`, so the two new parameters can be pre-seeded there for a new machine. When `.env` already has `LLM_URL` + `LLM_MODEL`, a freshly created database starts with AI **enabled**; the checkbox still turns it off or on.

How it works:

- The **✨ Polish with AI** button on the compose page sends the current text to `POST {LLM_URL}/chat/completions` (a missing `/v1` or `/chat/completions` is appended for you).
- The **Output** picker beside the button offers **Thread of posts** (keeps detail, one paragraph per post) or **One short post** (compressed into a single X post, at most 2 hashtags). Each mode uses its own prompt.
- **Long posts are condensed in steps**: up to 8,000 characters goes in one call; longer input (up to 20,000 characters) is cut into ~6,000-character parts, each summarised (numbers, names and links kept), and the rewrite runs on the condensed text. Every part is a model call, so it costs more time and money; the UI says “condensed in N steps”.
- Request parameters: `max_tokens` and `reasoning_effort` **come from Settings** (default 512 and `low`), plus `stream = false`. **No `temperature`** — OpenAI reasoning models reject it (`temperature is disabled for this model`).
- If the server answers 400 for a parameter it does not accept, the app removes that parameter and retries (up to 3 attempts); a model that wants `max_completion_tokens` gets the rename automatically. No config change needed.
- The prompt keeps the source language, forbids invented numbers/links, drops markdown, asks for a standalone opening line and paragraphs within the character limit; the model replies with JSON `{"content": "..."}` (code fences and stray preambles are stripped).
- The result replaces the editor text and an **Undo** button restores the original. Thread splitting is still done by the built-in engine with X's weighted-length rules.
- When the model is cut off by `max_tokens`, the app says “hit the N-token limit” instead of a confusing format error — shorten the post or raise `LLM_MAX_TOKENS` in Settings.
- The **Test connection** button uses the URL/key/model/**max_tokens**/**reasoning_effort** currently typed in the form, so you can try it before saving.
- `LLM_API` is encrypted with AES-256-GCM; the UI only shows the last four characters. Leaving it blank keeps the stored key; tick “Delete the stored key” to remove it.
- Jobs created from AI text store `ai_enabled = true` so you can tell them apart later.

AI output is still a draft — read it before publishing. `LLM_URL` is yours to set, so the server calls exactly that address: only point it at endpoints you trust (including `http://127.0.0.1:11434` for Ollama).

No manual migration: on startup the app adds the `llm_url`, `llm_api`, `llm_model`, `llm_max_tokens` and `llm_reasoning_effort` columns to an older `settings` table.

## Link handling in a thread

Set it in **Settings → Link handling** (and override it on the compose page):

| Policy | Behaviour |
| --- | --- |
| `keep` | Links stay where they are |
| `strip_params` | Drop `utm_*`/`fbclid`/`gclid`, keep the link |
| `first_post` | **Move every link into the first post**; later posts carry none |

Why `first_post`: X rejects (and charges $0.200 for) replies that contain a link. Moving links into the root post is the legitimate route — the root is a new post, so links are allowed; the rest are replies, so they stay clean. The first post gets exactly that much less character budget, so it never overflows. The policy also strips `utm_*`/`fbclid`. If the link block is too large for one post, the app fails with a clear message instead of cutting a link in half.

The app deliberately does **not** offer “broken link” tricks (`https ://abc.com`) to slip past X's filters: that circumvents platform controls (account-suspension risk) and leaves readers with a link nobody can click.

## Limits and safety

- Automatically fetched text is a draft: always re-read before publishing, and paste manually when Facebook blocks the request. AI is optional and also produces a draft; media is never uploaded or downloaded, and posts are not edited after splitting. Many Vietnamese accented characters weigh 2.
- Do not switch backend/account with pending, active, PARTIAL or UNKNOWN jobs.
- `UNKNOWN` means the post's outcome is uncertain: inspect X manually, never repost to guess. CLI cannot reconcile automatically; Continue does not clear UNKNOWN. There is no manual remote-ID confirmation UI yet.
- The CLI uses unofficial APIs: it can break, hit rate limits, violate platform terms or lead to account restrictions. Live posting has not been verified in this deployment.
- API costs are internal estimates, not invoices; CLI costs are not applicable, not a promise of free service.
- Securely back up the DB in `data/` and encryption key. Keep secrets out of logs/issue reports.
