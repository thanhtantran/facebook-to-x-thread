# Facebook → X Thread Publisher

[Tiếng Việt](README.md) · English

Paste Facebook text or a post link → preview a thread that fits X's weighted character limit → publish the replies → review history. Self-hosted, one user, one X account.

## Features

- **Fetch public Facebook posts from a link**: reads the page's bootstrap JSON, so long posts are not truncated like the embed; when Facebook blocks it, you get a clear error and can paste manually.
- **Thread splitting that follows X's rules**: weighted characters (Vietnamese, emoji, links), `i/n` numbering, sentence and paragraph boundaries first.
- **Three link policies**: keep as is, strip `utm_*`/`fbclid`, or move every link into the first post so replies are not rejected.
- **Optional AI rewriting**: any OpenAI-compatible endpoint, output as a thread or a single short post, long input condensed in steps.
- **Publishing through the official X API** (OAuth 2.0) or an unofficial CLI; background worker, retries, per-post status.
- **Job history and estimated cost**, with a threshold warning.
- **Light/dark theme and Vietnamese/English UI**, remembered in cookies.

## Quick start

### Docker

```sh
cp .env.example .env && chmod 600 .env
docker compose build

# Generate secrets with the image itself — no Python needed on the host
docker compose run --rm web python -m scripts.gen_key
docker compose run --rm web python -c "import secrets;print(secrets.token_urlsafe(48))"
docker compose run --rm web python -m scripts.create_admin --password "your-strong-password"

# Fill those three values into .env, plus APP_BASE_URL, X_CLIENT_ID, X_CLIENT_SECRET, X_REDIRECT_URI
docker compose up -d --build
```

Open `https://x.example.com` and sign in as `admin`.

> With `APP_ENV=production` the session cookie is `Secure`, so **HTTPS is required** (put it behind Caddy/nginx). For a LAN trial over `http://`, set `APP_ENV=development` and run `docker compose up -d`.

### Direct (Linux ARM64/aarch64, Python 3.12+)

```sh
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt

umask 077
.venv/bin/python -m scripts.bootstrap   # session key, encryption key, admin password
chmod 600 .env

./start.sh                              # or: HOST=127.0.0.1 PORT=8792 ./start.sh
```

`scripts.bootstrap` prints the admin password once — keep it, then change it with `python -m scripts.create_admin`.

## Configuration

Every variable is documented in [`.env.example`](.env.example).

| Variable | Meaning |
| --- | --- |
| `APP_ENV` | `development` (LAN HTTP) or `production` (HTTPS required) |
| `APP_BASE_URL` | Public URL of the app, used to build the OAuth link |
| `X_BACKEND` | `api` (default) or `twitter_cli` |
| `X_CLIENT_ID`, `X_CLIENT_SECRET` | X OAuth 2.0 confidential client |
| `X_REDIRECT_URI` | Must exactly match the callback in X Developer |
| `COST_WARN_USD` | Cost warning threshold for a single job |
| `LLM_URL`, `LLM_API`, `LLM_MODEL` | Endpoint, key and model for AI (optional) |
| `LLM_MAX_TOKENS`, `LLM_REASONING_EFFORT` | Output limit (default `1024`) and reasoning level (default `low`) |

AI settings can also be filled in **Settings**; values saved there win over `.env`. `LLM_API` is stored encrypted with AES-256-GCM and only the last four characters are shown.

## Connecting to X

**Official API (recommended)** — create an app in [X Developer](https://developer.x.com), enable an OAuth 2.0 confidential web client with scopes `tweet.read tweet.write users.read offline.access`, fill in `X_CLIENT_ID`, `X_CLIENT_SECRET`, `X_REDIRECT_URI`, then authorise through **Connections**.

**Unofficial CLI (optional)** — use [jackwener/twitter-cli](https://github.com/jackwener/twitter-cli): set `X_BACKEND=twitter_cli`, `TWITTER_BIN`, `TWITTER_USERNAME` and the `auth_token` + `ct0` cookies in `.env` (`chmod 600`). It relies on unofficial APIs: it can break, hit rate limits or affect your account.

## Link handling in a thread

| Policy | Behaviour |
| --- | --- |
| `keep` | Links stay where they are |
| `strip_params` | Drop `utm_*`/`fbclid`/`gclid`, keep the link |
| `first_post` | Move every link into the first post; later posts carry none |

`first_post` is the legitimate way to avoid X rejecting replies that contain a link: the root post may carry one, the rest are replies and stay clean. The app does not use broken-link tricks to slip past platform filters.

## Notes

- **Run exactly one worker** — do not run `./start.sh` alongside Docker, or jobs will be published twice.
- **Keep `ENCRYPTION_KEY` stable** — changing it makes the stored `LLM_API` and X tokens undecryptable.
- `docker compose down -v` **deletes all data**; normally use plain `down`. Back up both the `data` volume and `.env`.
- `UNKNOWN` means the post's outcome is unclear: check X before reposting.
- API costs are internal estimates: about **$0.015 per post**, **$0.200 per post with a link** — not an invoice.
- Fetched text and AI output are **drafts**: read them before publishing. Media is never downloaded.
- Reading public Facebook posts is unofficial: Facebook can change the markup or block requests at any time.
- Link not fetching? Run `.venv/bin/python -m scripts.probe_facebook "<link>"` to see which route is blocked.

---

Made with ♥ by [Tony Trần](https://tonytran.id.vn)
