# Facebook-to-X Thread Publisher
**Technical Design Specification — Version 1.0**  
**Date:** December 2026

## 1. Project Overview

Facebook-to-X Thread Publisher is a single-user web application that retrieves a Facebook post from its URL, converts the text into a sequence of X posts (a thread), and automatically publishes that thread to a connected X account.

The system must:

- Retrieve Facebook post text where the user/app is authorized to access it.
- Preserve the original text when AI is disabled.
- Split long content at sensible sentence and word boundaries.
- Count X weighted characters accurately.
- Include numbering within each post's character limit.
- Publish posts in order, with each post replying to the previous post.
- Recover safely from partial publishing failures without duplicating posts.
- Offer optional AI-assisted rewriting, disabled by default.

### 1.1 Version 1 scope

| Item | Decision |
|---|---|
| Publishing platform | X only |
| Input | Facebook post URL |
| Publishing mode | Automatic |
| AI | Optional, default OFF |
| Account model | Single-user |
| Interface | Web application |
| Content languages | Vietnamese and multilingual |
| Backend | Python + FastAPI |
| Database | SQLite |
| Deployment | Docker Compose |

**Core principle:** The splitter must work independently of AI. AI must never modify content unless explicitly enabled.

## 2. System Architecture

```text
Web Dashboard
  URL Input · Preview · Settings · Publishing History
                 |
                 v
           FastAPI Backend
  Authentication · API · Workflow Orchestration
                 |
       +---------+----------+
       |                    |
       v                    v
Facebook Fetcher       Optional AI Engine
URL · Metadata         Rewrite · Optimize
Content Extraction     Preserve Meaning
       |                    |
       +---------+----------+
                 |
                 v
          Smart Splitter
     X Character Counting
       Semantic Segmentation
                 |
                 v
          Publisher Engine
      X API · Thread Sequencing
          Retry · Recovery
                 |
                 v
          SQLite Storage
   Jobs · Posts · OAuth · Logs
                 |
                 v
             X API v2
       Create Post · Reply Chain
```

Keep modules independent so future platforms can be added without rewriting the splitter or job engine.

## 3. Facebook URL Fetcher

Facebook URL retrieval is a major technical risk. Do not assume that every Facebook URL can be fetched. Facebook content may require authentication, permissions, or access to a Page.

### 3.1 Supported URL patterns

The URL parser should recognize common forms, including:

- `https://www.facebook.com/{username}/posts/{post_id}`
- `https://www.facebook.com/permalink.php?story_fbid=...`
- `https://www.facebook.com/{username}/photos/...`
- `https://m.facebook.com/...`
- `https://web.facebook.com/...`
- `https://fb.watch/...` — video URLs are outside the text-post MVP.

Normalize the hostname and remove irrelevant tracking parameters while preserving the canonical permalink.

### 3.2 Fetch adapters

Use a common adapter interface:

| Adapter | Intended use |
|---|---|
| Facebook Graph API | Content the app is authorized to access |
| Public Page Fetcher | Public content that can be accessed legitimately |
| Manual Content Fallback | User pastes text when URL retrieval fails |

Do not build the product around brittle HTML scraping. Graph API access depends on the applicable Meta permissions and access tokens. Third-party public Page content may require Page Public Content Access. Personal, private-group, or login-restricted posts must not be treated as generally retrievable.

### 3.3 Fetch workflow

```text
Facebook URL
    |
URL Validator
    |
Facebook URL Parser
    |
Select Fetch Adapter
    |
Graph API / Public Page Fetcher
    |
Content Extraction
    |
Normalize Text
    |
Content Validation
    |
Return to Dashboard
```

### 3.4 Unified fetch result

```json
{
  "source_platform": "facebook",
  "source_url": "https://www.facebook.com/...",
  "canonical_url": "https://www.facebook.com/...",
  "post_id": "123456789",
  "author": "Page Name",
  "content": "Original Facebook post content...",
  "created_at": null,
  "attachments": [],
  "fetch_method": "graph_api",
  "fetch_status": "success"
}
```

Fields that cannot be retrieved must be `null`; do not guess.

### 3.5 Extraction rules

- Extract the main post text.
- Preserve Vietnamese diacritics, emoji, meaningful line breaks, and symbols.
- Exclude interface text such as Like, Comment, and Share.
- Do not include comments or related posts automatically.
- Preserve meaningful URLs in the post body.
- Detect partial or truncated content. Never silently publish an incomplete fetch.

If URL fetching fails, offer a manual text input fallback in the same workflow and clearly mark the source as manually supplied.

## 4. Content Processing Engine

### 4.1 Normalizer

Responsibilities:

- Normalize Unicode to NFC.
- Normalize line endings.
- Remove unnecessary control characters.
- Preserve meaningful whitespace and paragraph breaks.
- Preserve meaningful URLs.
- Save an immutable `original_content`.

Keep separate versions:

| Field | Meaning |
|---|---|
| `original_content` | Content retrieved from Facebook |
| `processed_content` | Content after optional AI or editing |

When AI is disabled, processed content must remain identical to the normalized original content.

### 4.2 Optional AI Engine

AI is an independent module, configurable globally and per job.

Modes:

1. **Off — Preserve Original:** No rewriting; only split into a thread.
2. **Optimize for X:** Improve phrasing for X while preserving meaning.
3. **Summarize & Adapt:** Shorten and restructure as a thread; changes to structure and length are permitted.

Default: **Off**.

The AI provider should use an adapter interface so OpenAI API or compatible providers can be changed without changing the rest of the application.

Expected structured output:

```json
{
  "optimized_content": "Optimized content...",
  "changes": [
    "Shortened repetitive sentences",
    "Improved paragraph transitions"
  ],
  "meaning_preserved": true
}
```

AI rules:

- Do not invent facts, statistics, events, or citations.
- Do not introduce opinions the author did not express.
- Do not add hashtags or promotional language automatically.
- Do not remove material information.
- Preserve the original text for comparison and recovery.
- Validate AI output before it can enter the publishing workflow.
- If AI fails or validation fails, stop the job; do not silently publish an unintended version.

## 5. Smart Thread Splitter — Core Engine

The splitter is the most important component.

### 5.1 X character counting

Do not use Python's `len(text)` as the X character counter.

Use the `twitter-text` parser/library or a verified compatible implementation of X's current text rules.

The requested weighting model is:

| Content | Weight |
|---|---:|
| Ordinary Latin characters | 1 |
| URL | 23 |
| Emoji | 2 |
| Chinese, Japanese, Korean (CJK) characters | 2 |

Important implementation details:

- Recognize URLs as entities and count each URL as 23, regardless of its literal length.
- Handle emoji as complete Unicode sequences/grapheme clusters, including skin tones, flags, and joined emoji.
- Do not count individual code points as if each were a visible character.
- Verify the implementation against the current X text parser test vectors and platform documentation.

Reference: https://github.com/twitter/twitter-text

### 5.2 Numbering

Numbering is enabled by default.

Example:

```text
Post 1: Opening content... 1/4
Post 2: Continuation... 2/4
Post 3: Further content... 3/4
Post 4: Conclusion... 4/4
```

The suffix is part of the 280 weighted-character limit.

Implementation requirements:

1. Produce an initial segmentation.
2. Calculate the current total post count.
3. Include the correct suffix in every post.
4. Re-split any post that exceeds the limit after adding its suffix.
5. Recalculate until the post count and suffixes are stable.
6. Validate every final post.

Never split first and append numbering afterward without revalidation.

### 5.3 Boundary priority

Prefer breaks in this order:

1. Sentence endings (`.`, `!`, `?`).
2. Paragraph boundaries.
3. Semantically reasonable punctuation such as semicolons, colons, and commas.
4. Whitespace between words.
5. Split a word only if it is longer than the entire available post limit.

Avoid splitting inside URLs, email addresses, abbreviations, or emoji sequences whenever possible.

### 5.4 Splitter pseudocode

```python
def split_thread(content, max_weight=280, numbering=True):
    sentences = sentence_tokenize(content)
    posts = []
    current = ""

    for sentence in sentences:
        candidate = join_text(current, sentence)

        if weighted_length(candidate) <= max_weight:
            current = candidate
            continue

        if current:
            posts.append(current)
            current = ""

        if weighted_length(sentence) <= max_weight:
            current = sentence
        else:
            chunks = split_by_words(sentence, max_weight)
            posts.extend(chunks[:-1])
            current = chunks[-1]

    if current:
        posts.append(current)

    if numbering:
        posts = stabilize_suffix_and_split(
            posts,
            max_weight=max_weight
        )

    validate_all_posts(posts, max_weight)
    return posts
```

This is architectural pseudocode. `sentence_tokenize`, `weighted_length`, `split_by_words`, and `stabilize_suffix_and_split` must be implemented as separate, tested modules.

### 5.5 Validation

Every post must pass:

- Weighted length is at most 280.
- Numbering suffix is included in the count.
- No content is lost or duplicated.
- Original content order is preserved.
- No empty post is produced.
- No post consists only of a suffix.
- URLs are not split.
- Emoji sequences are not split.

The same input and configuration must produce deterministic output.

## 6. X Publisher Engine

### 6.1 X API integration

Use the official X API v2. Do not use Selenium, Playwright, or browser automation as a substitute for publishing APIs.

Endpoint:

```http
POST https://api.x.com/2/tweets
```

Use user-context authentication with OAuth 2.0 Authorization Code Flow with PKCE.

Expected scopes:

- `tweet.read`
- `tweet.write`
- `users.read`
- `offline.access`

The X account must authorize the application to publish posts.

Reference: https://docs.x.com/x-api/posts/create-post

### 6.2 Thread publishing

X thread publishing requires sequential post creation.

First post:

```json
{
  "text": "Post 1/3 content"
}
```

Second post:

```json
{
  "text": "Post 2/3 content",
  "reply": {
    "in_reply_to_tweet_id": "200000000001"
  }
}
```

Third post:

```json
{
  "text": "Post 3/3 content",
  "reply": {
    "in_reply_to_tweet_id": "200000000002"
  }
}
```

Each subsequent post must reply to the immediately preceding post.

### 6.3 Publishing states

| State | Meaning |
|---|---|
| `PENDING` | Waiting to publish |
| `PUBLISHING` | Publishing in progress |
| `COMPLETED` | All posts published |
| `PARTIAL` | Some posts published, then failure |
| `FAILED` | Failed before any post was published |
| `CANCELLED` | Cancelled before publishing |
| `UNKNOWN` | Request outcome is uncertain and must be reconciled |

### 6.4 Failure handling and duplicate prevention

Example: posts 1 and 2 succeed, but post 3 fails.

The system must not publish posts 1 and 2 again.

Persist the state of every post:

```json
{
  "job_id": "job_001",
  "status": "PARTIAL",
  "posts": [
    {
      "index": 1,
      "status": "PUBLISHED",
      "x_post_id": "200000000001"
    },
    {
      "index": 2,
      "status": "PUBLISHED",
      "x_post_id": "200000000002"
    },
    {
      "index": 3,
      "status": "FAILED",
      "x_post_id": null
    }
  ]
}
```

On retry:

1. Load the existing job.
2. Find the last successfully published post.
3. Retrieve its X post ID.
4. Publish the next post as a reply to that ID.
5. Continue until complete.

**Timeout handling:** A timeout does not prove that X failed to create a post. Mark the post `UNKNOWN`, reconcile the outcome before retrying, and avoid creating a duplicate.

### 6.5 Rate limits and retries

| Error | Handling |
|---|---|
| HTTP 429 | Respect `Retry-After` or reset headers |
| HTTP 500/502/503 | Exponential backoff |
| HTTP 401 | Refresh OAuth token; stop if refresh fails |
| HTTP 403 | Stop and report permissions/access error |
| HTTP 400 | Stop and report invalid request/content |
| Network timeout | Reconcile before retry |

Default retry limit: 5 attempts for retryable errors. Never retry indefinitely.

## 7. Database Design

Use SQLite for the single-user MVP.

### 7.1 `settings`

| Field | Type | Description |
|---|---|---|
| id | INTEGER | Primary key |
| ai_enabled | BOOLEAN | AI toggle |
| ai_provider | TEXT | Provider |
| ai_model | TEXT | Model |
| numbering_enabled | BOOLEAN | Thread numbering |
| max_characters | INTEGER | Default 280 |
| auto_publish | BOOLEAN | Automatic publishing |
| retry_limit | INTEGER | Retry count |
| created_at | DATETIME | Creation time |
| updated_at | DATETIME | Update time |

### 7.2 `social_accounts`

| Field | Type | Description |
|---|---|---|
| id | INTEGER | Primary key |
| platform | TEXT | `x` |
| account_id | TEXT | X user ID |
| username | TEXT | X username |
| access_token | TEXT | Encrypted |
| refresh_token | TEXT | Encrypted |
| token_expires_at | DATETIME | Expiration |
| connected_at | DATETIME | Connection time |

### 7.3 `source_posts`

Stores retrieved Facebook posts.

| Field | Type | Description |
|---|---|---|
| id | INTEGER | Primary key |
| source_url | TEXT | Original URL |
| canonical_url | TEXT | Canonical URL |
| source_post_id | TEXT | Facebook post ID |
| original_content | TEXT | Original text |
| content_hash | TEXT | SHA-256 |
| author | TEXT | Author |
| fetch_method | TEXT | Adapter used |
| fetch_status | TEXT | Fetch state |
| fetched_at | DATETIME | Fetch time |

### 7.4 `publishing_jobs`

| Field | Type | Description |
|---|---|---|
| id | TEXT | Job UUID |
| source_post_id | INTEGER | Foreign key |
| processed_content | TEXT | Processed content |
| ai_enabled | BOOLEAN | Whether AI was used |
| status | TEXT | Job state |
| total_posts | INTEGER | Total posts |
| published_posts | INTEGER | Published posts |
| error_message | TEXT | Error |
| created_at | DATETIME | Creation time |
| completed_at | DATETIME | Completion time |

### 7.5 `thread_posts`

| Field | Type | Description |
|---|---|---|
| id | INTEGER | Primary key |
| job_id | TEXT | Foreign key |
| sequence | INTEGER | Post order |
| content | TEXT | Post content |
| weighted_length | INTEGER | X weighted length |
| status | TEXT | Post state |
| x_post_id | TEXT | X post ID |
| parent_x_post_id | TEXT | Previous post ID |
| retry_count | INTEGER | Retry count |
| error_message | TEXT | Error |

### 7.6 `activity_logs`

Record:

- Facebook fetch operations.
- AI processing.
- Thread splitting.
- X publishing.
- Retries and recovery.
- OAuth token refresh.
- Errors.

Never write raw access or refresh tokens to logs.

## 8. Backend API Design

FastAPI provides the internal API.

| Method | Endpoint | Function |
|---|---|---|
| GET | `/api/health` | Health check |
| POST | `/api/source/fetch` | Fetch Facebook URL |
| GET | `/api/source/{id}` | Get fetched source |
| POST | `/api/jobs` | Create publishing job |
| GET | `/api/jobs` | List jobs |
| GET | `/api/jobs/{id}` | Job details |
| POST | `/api/jobs/{id}/retry` | Resume failed job |
| POST | `/api/jobs/{id}/cancel` | Cancel job before publishing |
| GET | `/api/jobs/{id}/posts` | Get thread posts |
| POST | `/api/ai/optimize` | Optimize content |
| GET | `/api/settings` | Read settings |
| PUT | `/api/settings` | Update settings |
| GET | `/api/x/account` | Connected X account |
| GET | `/api/x/oauth/start` | Start OAuth |
| GET | `/api/x/oauth/callback` | OAuth callback |
| POST | `/api/x/disconnect` | Disconnect X |

### 8.1 Job creation

Request:

```http
POST /api/jobs
Content-Type: application/json
```

```json
{
  "facebook_url": "https://www.facebook.com/example/posts/123",
  "ai_enabled": false,
  "ai_mode": "off",
  "numbering": true,
  "auto_publish": true
}
```

Response:

```json
{
  "job_id": "job_001",
  "status": "PENDING",
  "message": "Job created"
}
```

The backend processes the job asynchronously. The frontend can poll `GET /api/jobs/{id}` or use Server-Sent Events (SSE) for progress updates.

## 9. Web Dashboard

The dashboard contains five main areas:

1. **Dashboard:** Enter Facebook URL, start processing, and view status.
2. **Jobs:** List conversion and publishing jobs.
3. **Job Detail:** Original content, generated thread, and publishing result.
4. **Settings:** AI, numbering, retry, and auto-publish settings.
5. **Connections:** Connect or disconnect X account.

### 9.1 Dashboard workflow

1. User enters a Facebook URL.
2. System fetches the post.
3. System validates content completeness.
4. AI processes content if enabled.
5. Splitter generates thread posts.
6. All posts pass validation.
7. System automatically publishes to X.
8. Dashboard displays progress and result.

No second Publish click is required because automatic publishing is the selected mode.

### 9.2 Automatic-publishing safeguards

Do not publish automatically if:

- Content could not be fetched completely.
- No X account is connected.
- OAuth cannot be refreshed.
- Splitter validation fails.
- AI output fails validation.
- The source has already been published and the user has not explicitly confirmed republishing.

## 10. Background Worker and Job Processing

Do not perform the entire workflow inside an HTTP request. Facebook retrieval, AI processing, and sequential publishing can take time.

For the single-user MVP, use a SQLite-backed job queue and an independent Python worker. Redis and Celery are unnecessary initially.

```text
FastAPI
   |
SQLite Job Queue
   |
Independent Python Worker
   |
   +-- Facebook Fetcher
   +-- AI Processor (optional)
   +-- Smart Splitter
   +-- X Publisher
   |
Update Job Status
   |
Frontend SSE
```

Worker requirements:

- Run independently of FastAPI.
- Process one publishing job at a time in the MVP.
- Recover unfinished jobs after service restart.
- Persist state before and after every publishing operation.
- Prevent concurrent processing of the same job.
- Use SQLite transactions and a lease/locking mechanism.

## 11. Duplicate Prevention

Implement two layers.

### 11.1 Source deduplication

Generate a fingerprint from:

```text
SHA256(canonical_url + normalized_content_hash)
```

If the same source has already been published successfully, warn the user and do not automatically publish it again.

### 11.2 Job idempotency

- Every job has a UUID.
- Every thread post has a sequence number and individual state.
- A worker restart resumes the existing job.
- Do not create a new job as a side effect of recovery.
- Provide an explicit Force Republish action for intentional reposting.

## 12. Security Design

| Component | Requirement |
|---|---|
| Dashboard | Single-user authentication |
| Password | Argon2id or bcrypt |
| OAuth | PKCE |
| Access token | Encrypted at rest |
| Refresh token | Encrypted at rest |
| HTTPS | Required for external access |
| API | Session authentication |
| Logs | No secrets or tokens |
| Database | Restricted file permissions |
| Backup | Encrypted |

### 12.1 Facebook URL security and SSRF prevention

Because the fetcher accepts user-provided URLs, protect it against Server-Side Request Forgery (SSRF).

- Allow only valid Facebook domains.
- Block localhost, private IP ranges, and link-local IPs.
- Validate DNS resolution.
- Prevent redirects to unapproved domains.
- Limit response size and connection time.
- Do not execute arbitrary JavaScript or download arbitrary files.
- Never use a user-supplied URL directly as a Graph API endpoint.

## 13. Technology Stack

| Layer | Technology | Role |
|---|---|---|
| Frontend | HTML + Tailwind CSS + Vanilla JS | Dashboard |
| Backend | Python 3.12+ / FastAPI | REST API |
| ASGI | Uvicorn | Application server |
| Database | SQLite | Persistent storage |
| ORM | SQLAlchemy 2 | Database access |
| Migrations | Alembic | Schema migrations |
| HTTP client | httpx | API requests |
| HTML parsing | BeautifulSoup4 | Public content parsing |
| Text processing | twitter-text | X character counting |
| AI | OpenAI-compatible API | Optional optimization |
| X integration | X API v2 | Publishing |
| Background | Independent Python worker | Job execution |
| Realtime | SSE | Progress updates |
| Authentication | OAuth 2.0 PKCE | X authorization |
| Deployment | Docker Compose | Deployment |

Use a verified `twitter-text` implementation or compatible wrapper. Do not replace it with a simplistic custom character counter.

### 13.1 X API cost

X Developer Platform uses usage-based pricing in some access tiers. Pricing and limits can change. Verify the current rate in the X Developer Console before deployment.

For illustration only, if a create-post request costs USD 0.015:

| Posts | Example cost |
|---:|---:|
| 3 | $0.045 |
| 5 | $0.075 |
| 10 | $0.150 |
| 20 | $0.300 |

This is an arithmetic example, not a guaranteed current price. Other API costs and account limits may apply.

## 14. Repository Structure

```text
facebook-to-x-publisher/
│
├── app/
│   ├── main.py
│   ├── config.py
│   │
│   ├── api/
│   │   ├── source.py
│   │   ├── jobs.py
│   │   ├── settings.py
│   │   ├── accounts.py
│   │   └── oauth.py
│   │
│   ├── core/
│   │   ├── security.py
│   │   ├── encryption.py
│   │   ├── exceptions.py
│   │   └── logging.py
│   │
│   ├── fetchers/
│   │   ├── base.py
│   │   ├── facebook_parser.py
│   │   ├── graph_api.py
│   │   └── public_page.py
│   │
│   ├── processors/
│   │   ├── normalizer.py
│   │   ├── sentence_tokenizer.py
│   │   └── content_validator.py
│   │
│   ├── ai/
│   │   ├── base.py
│   │   ├── provider.py
│   │   ├── optimizer.py
│   │   └── prompts.py
│   │
│   ├── splitter/
│   │   ├── counter.py
│   │   ├── url_parser.py
│   │   ├── segmenter.py
│   │   ├── numbering.py
│   │   └── validator.py
│   │
│   ├── publishers/
│   │   ├── base.py
│   │   └── x_publisher.py
│   │
│   ├── workers/
│   │   ├── worker.py
│   │   ├── queue.py
│   │   └── recovery.py
│   │
│   ├── database/
│   │   ├── models.py
│   │   ├── session.py
│   │   └── migrations/
│   │
│   └── services/
│       ├── fetch_service.py
│       ├── processing_service.py
│       ├── publishing_service.py
│       └── job_service.py
│
├── frontend/
│   ├── index.html
│   ├── assets/
│   │   ├── css/
│   │   ├── js/
│   │   └── images/
│   └── pages/
│
├── tests/
│   ├── test_facebook_fetcher.py
│   ├── test_normalizer.py
│   ├── test_counter.py
│   ├── test_splitter.py
│   ├── test_numbering.py
│   ├── test_x_publisher.py
│   ├── test_job_recovery.py
│   └── test_duplicate_prevention.py
│
├── data/
│   └── .gitkeep
│
├── scripts/
│   ├── init_db.py
│   └── create_admin.py
│
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

## 15. Deployment Architecture

Use Docker Compose. Kubernetes is not needed for the single-user MVP.

```text
Docker Compose
      |
      +-- Reverse Proxy
      |     Nginx / Caddy · HTTPS
      |
      +-- Web Service
      |     FastAPI + Uvicorn
      |
      +-- Worker Service
      |     Python background worker
      |
      +-- Persistent Volume
            SQLite · Encryption Key · Logs
```

### 15.1 Environment variables

```env
APP_ENV=production
APP_SECRET_KEY=
DATABASE_URL=sqlite:///./data/app.db

ADMIN_USERNAME=admin
ADMIN_PASSWORD_HASH=

X_CLIENT_ID=
X_CLIENT_SECRET=
X_REDIRECT_URI=

ENCRYPTION_KEY=

AI_ENABLED=false
AI_PROVIDER=openai
AI_API_KEY=
AI_MODEL=

MAX_X_CHARACTERS=280
THREAD_NUMBERING=true
AUTO_PUBLISH=true

WORKER_POLL_INTERVAL=2
WORKER_RETRY_LIMIT=5
```

Generate unique secrets for each installation. Never commit `.env` or secrets to Git.

### 15.2 Resource requirements

Suggested starting point:

- CPU: 2 cores or more.
- RAM: 1–2 GB.
- Storage: 2–5 GB.
- OS: Debian 12/13 or Ubuntu 24.04.
- Python: 3.12 or newer.

No GPU or NPU is required. AI runs through an external API.

## 16. Testing Strategy

### 16.1 Splitter tests

| Test case | Expected result |
|---|---|
| Long Vietnamese post | Correct segmentation |
| Emoji | Correct weighting |
| URL | Counts as 23 |
| Japanese text | Correct CJK weighting |
| Paragraph breaks | Meaningful structure preserved |
| Multiple punctuation marks | Sentence boundaries preferred |
| Long word | Handled according to boundary rules |
| Numbering | Suffix remains within 280 |
| Very long post | No content loss |
| Long URL | URL is not split |

### 16.2 Publisher tests

- Publish one post successfully.
- Publish a three-post thread.
- Publish a twenty-post thread.
- OAuth token expiration.
- Refresh token failure.
- X API 429 response.
- X API timeout after request submission.
- Worker restart during a thread.
- Retry the last failed post.
- Verify that already published posts are not duplicated.

### 16.3 End-to-end test

```text
Input Facebook URL
       |
Fetch original content
       |
Normalize content
       |
AI disabled
       |
Split into 5 posts
       |
Validate all 5 posts
       |
Auto publish to X
       |
Verify 5 X post IDs
       |
Verify reply chain
       |
Job COMPLETED
```

Use a mocked X API for unit and integration tests. Only run live publishing tests on a designated test account after explicitly confirming the action.

## 17. Acceptance Criteria

| ID | Requirement | Acceptance condition |
|---|---|---|
| AC01 | Facebook URL | Valid URL recognized |
| AC02 | Fetch | Authorized content retrieved |
| AC03 | Normalizer | Unicode preserved |
| AC04 | AI Off | Original content preserved |
| AC05 | AI On | Meaning preserved and output validated |
| AC06 | Splitter | Every post ≤ 280 weighted characters |
| AC07 | Numbering | Suffix included in limit |
| AC08 | Content integrity | No loss or duplication |
| AC09 | OAuth | X account connects successfully |
| AC10 | Auto publish | Publishing starts after validation |
| AC11 | Thread | Correct order and reply chain |
| AC12 | Recovery | Resume from first unpublished post |
| AC13 | Duplicate prevention | No automatic duplicate publishing |
| AC14 | History | Publishing history available |
| AC15 | Security | Tokens are not exposed |

## 18. Implementation Roadmap

### Phase 1 — Core Splitter

- Normalizer.
- X weighted character counter.
- Sentence-aware splitter.
- Numbering.
- Validation.
- Unit tests.

### Phase 2 — Facebook Fetcher

- URL parser.
- Graph API adapter.
- Public Page adapter.
- Content extraction.
- Error handling.

### Phase 3 — X Publisher

- OAuth 2.0 PKCE.
- X API integration.
- Thread creation.
- Retry and recovery.
- Duplicate prevention.

### Phase 4 — Dashboard and AI

- Web dashboard.
- Job management.
- Publishing history.
- Optional AI provider.
- Realtime status.

### Phase 5 — Production

- Docker deployment.
- Security hardening.
- Backup.
- End-to-end testing.
- Documentation.

## 19. Critical Engineering Decisions

### 19.1 Facebook Fetcher is platform-dependent

Do not promise that every Facebook URL can be retrieved. Personal posts, private groups, and login-restricted content may not be accessible. Build adapters and a manual-content fallback from the beginning.

### 19.2 Splitter must be independent of AI

The splitter is the reusable core. Removing AI or changing providers must not affect deterministic splitting behavior.

### 19.3 Publisher must recover safely

If a ten-post thread fails at post seven, the system must not publish the first six posts again. Recovery is a production requirement, not a future enhancement.

### 19.4 Automatic publishing needs safeguards

Automatic publishing must only begin after fetch completeness, AI output (if used), character limits, numbering, and content-integrity checks all pass.

## 20. Reference Documentation

- X API — Create Post: https://docs.x.com/x-api/posts/create-post
- X Developer Documentation: https://docs.x.com/
- Twitter Text — Character Counting: https://github.com/twitter/twitter-text
- Meta Graph API: https://developers.facebook.com/docs/graph-api/
- Facebook Graph API — Post: https://developers.facebook.com/docs/graph-api/reference/post/
- FastAPI: https://fastapi.tiangolo.com/
- SQLAlchemy 2: https://docs.sqlalchemy.org/en/20/

---

## Final Product Configuration

| Property | Version 1 configuration |
|---|---|
| Product | Facebook-to-X Thread Publisher |
| Input | Facebook URL |
| Output | X Thread |
| Character limit | 280 weighted characters |
| Numbering | Enabled |
| AI | Optional, default OFF |
| Publishing | Automatic |
| Account | Single-user |
| Backend | FastAPI |
| Database | SQLite |
| Deployment | Docker Compose |
| Worker | Independent Python process |

## Architecture Conclusion

Use a **Modular Monolith + Independent Background Worker** architecture rather than microservices.

This is appropriate because:

- The product serves one X account.
- Processing volume is low.
- Redis, Kafka, and Kubernetes are unnecessary for the MVP.
- Deployment, backup, and upgrades remain simple.
- Additional publishing platforms can be added later through adapters.

The specification above defines the scope and technical requirements for an implementation agent to build the first production-ready version.
