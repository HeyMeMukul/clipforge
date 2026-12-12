# Posting setup: your channel -> YouTube + Instagram

Important: **Vyro's connection is not posting access.** Vyro links your accounts so it can read
analytics and verify views. To upload from this machine we need our own Google OAuth app and our own
Meta app. That is what this guide sets up.

Accounts:

- Gmail: `your.channel@gmail.com`
- YouTube: <https://youtube.com/@Highlightiva>
- Instagram: <https://www.instagram.com/yourchannel/>
- Vyro: connected (manual submission only)

---

## Part A — YouTube (the easy one)

### A1. Google Cloud project

1. Open <https://console.cloud.google.com> while logged in as `your.channel@gmail.com`.
2. Top bar -> project selector -> **New project** -> name `your-youtube-project` -> Create.
3. Make sure the new project is selected.

### A2. Enable the two APIs

1. **APIs & Services -> Library**.
2. Search **YouTube Data API v3** -> Enable.
3. Search **YouTube Analytics API** -> Enable (used for retention/shares/follows in the lab).

### A3. OAuth consent screen

1. **APIs & Services -> OAuth consent screen**.
2. User type: **External** -> Create.
3. App name: `Your Channel ClipForge`. Support email: your Gmail.
4. Scopes: leave default for now; the app requests them at login.
5. **Test users** -> add `your.channel@gmail.com`.
6. Save. The app can stay in **Testing** for your own channel.

### A4. Desktop OAuth client

1. **APIs & Services -> Credentials -> Create credentials -> OAuth client ID**.
2. Application type: **Desktop app**. Name: `clipforge-desktop`.
3. **Download JSON**.
4. Save it exactly here:

   ```
   /path/to/clipforge/data/credentials/client_secret.json
   ```

### A5. Authorise once

```bash
cd /path/to/clipforge
.venv/bin/python scripts/youtube_oauth.py
```

A browser opens. Log in as **your.channel@gmail.com**, grant the YouTube permissions.
The token is saved to `data/credentials/youtube_token.json` (gitignored, never share it).

### A6. Verify

```bash
.venv/bin/python scripts/check_accounts.py
```

You should see `channel: HIGHLIGHTIVA` and `analytics: authorised`.

### A7. First test upload

Use a real rendered clip and publish it **unlisted** first:

```bash
.venv/bin/clipforge publish <clip_id> --platform youtube --privacy unlisted
```

Open the returned `youtube.com/shorts/...` link and confirm it plays vertically.

**If the upload is private and cannot be made public:** your Cloud project has not passed Google's
YouTube API compliance audit. New/unverified projects have API uploads forced to private. Until the
audit clears, use the manual bridge:

```bash
.venv/bin/clipforge export <clip_id>
# upload video.mp4 in YouTube Studio, then:
.venv/bin/clipforge attach <clip_id> <youtube-url>
```

Full details and the audit request: `docs/YOUTUBE_AUDIT.md`.

### A8. Go public

Only after the audit clears. Until then, a public API upload will be silently downgraded to private.
After approval:

```yaml
# config/settings.yaml
publish:
  youtube:
    privacy: public
    daily_limit: 3
```

YouTube quota: 10,000 units/day, one upload = 1,600 -> about 6 uploads/day max. We cap at 3.

---

## Part B — Instagram Reels (the fiddly one)

Instagram's Content Publishing API only works for **Business or Creator** accounts linked to a
**Facebook Page**, through a **Meta app**. A personal IG account cannot publish via API.

### B1. Convert and link

1. Instagram app -> Settings -> Account type -> **Creator** (or Business).
2. Create a Facebook Page named **HIGHLIGHTIVA** (if you do not have one).
3. Instagram -> Settings -> **Linked accounts** -> link the Facebook Page.
4. Confirm the Page shows the IG account under **Page settings -> Linked accounts**.

### B2. Create the Meta app

1. Open <https://developers.facebook.com/apps> while logged in as the Facebook account that owns
   the Page.
2. **Create app** -> use case **Other** -> type **Business** -> name `Your Channel ClipForge`.
3. In the app dashboard, add the **Instagram Graph API** product.
4. You do **not** need Instagram Basic Display; that is the wrong API.

### B3. Get a long-lived token

Use the **Graph API Explorer** (<https://developers.facebook.com/tools/explorer/>):

1. Select your app.
2. Add permissions:
   - `instagram_basic`
   - `instagram_content_publish`
   - `pages_show_list`
   - `pages_read_engagement`
   - `business_management`
3. **Generate Access Token** -> log in -> grant everything.
4. Copy the short-lived token.

Exchange it for a long-lived token (60 days):

```bash
curl -G "https://graph.facebook.com/v23.0/oauth/access_token" \
  -d grant_type=fb_exchange_token \
  -d client_id=YOUR_APP_ID \
  -d client_secret=YOUR_APP_SECRET \
  -d fb_exchange_token=SHORT_LIVED_TOKEN
```

Save the `access_token` from the response.

### B4. Resolve the Page ID and IG user ID

```bash
curl "https://graph.facebook.com/v23.0/me/accounts?access_token=LONG_LIVED_TOKEN"
```

Copy the Page `id` for HIGHLIGHTIVA. Then:

```bash
curl "https://graph.facebook.com/v23.0/PAGE_ID?fields=instagram_business_account&access_token=LONG_LIVED_TOKEN"
```

The `instagram_business_account.id` is your **IG_USER_ID**.

### B5. Configure

`.env`:

```bash
IG_USER_ID=1784...
META_ACCESS_TOKEN=EAAG...
```

`config/settings.yaml`:

```yaml
publish:
  instagram:
    enabled: true
    daily_limit: 3
```

### B6. Verify

```bash
.venv/bin/python scripts/check_accounts.py
```

Expected: `200 {"username":"highlightiva","account_type":"CREATOR"}` (or BUSINESS).

### B7. First test post

```bash
.venv/bin/clipforge publish <clip_id> --platform instagram
```

The adapter:
1. creates a resumable Reels container,
2. uploads the MP4,
3. polls `status_code` until `FINISHED`,
4. publishes it,
5. stores the permalink.

If it fails, the error is shown in the CLI and in the review UI. The most common causes are below.

### B8. Token refresh

The long-lived token lasts about 60 days. Put a reminder every 50 days and re-run B3-B5.
If you skip it, posting fails with `Session has expired` or `Invalid OAuth access token`.

### B9. App review (only if needed)

In **Development mode**, only people with a role on the app (admin/developer/tester) can publish.
That is fine for your own account. If Meta rejects the publish with `(#10) Application does not have
permission`, you need **Advanced Access** for `instagram_content_publish` via App Review, or the IG
account is not correctly linked to the Page/app role.

For a single personal account, try adding the Facebook account as an app **Admin** and the IG
account as a **Tester** first.

---

## Part C — The daily posting loop

```bash
# 1. approve once in the review UI
.venv/bin/clipforge review

# 2. YouTube (public, or unlisted for the first test)
.venv/bin/clipforge publish <clip_id> --platform youtube

# 3. Instagram (status can be "published" from YouTube; the duplicate check is per platform)
.venv/bin/clipforge publish <clip_id> --platform instagram

# 4. track both
.venv/bin/clipforge track
```

In the review UI, the buttons are **YouTube (P)** and **Instagram (I)**. Approving and publishing on
one platform does not block the other. The endpoint refuses a second post to the same platform.

### Scheduling

- **YouTube:** `clipforge publish <clip_id> --platform youtube --schedule 2026-11-19T18:30:00Z`
  uploads as private and flips to public at that UTC time.
- **Instagram:** the Graph API publishes immediately. Schedule via Meta Business Suite, or run
  `clipforge publish` from cron at the target time.

---

## Part D — Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `Missing .../client_secret.json` | OAuth client not saved | download the Desktop client JSON to that exact path |
| YouTube upload appears private | project not audited | request YouTube API compliance audit; test with unlisted |
| `quotaExceeded` | 10k units/day | wait for midnight PT; max ~6 uploads/day |
| `redirect_uri_mismatch` | wrong OAuth client type | create a **Desktop app** client, not Web |
| IG `(#10) Application does not have permission` | app review/role/link | add app role, link Page, or submit for Advanced Access |
| IG `The user is not an Instagram Business` | personal account | switch to Creator/Business and link the Page |
| IG `Media not ready` | container still processing | the adapter polls 90s; retry or use a shorter clip |
| IG `Invalid OAuth access token` | token expired | refresh the long-lived token (B3-B5) |
| IG `Unsupported video format` | wrong codec/size | MP4 H.264/AAC, 9:16, <90s, <1GB |
| IG `rate limit` | too many posts | cap at 3/day; the API limit is far higher, but spam looks like spam |

## Part E — What not to do

- Do not give anyone your Google/Meta password. OAuth only.
- Do not create multiple Vyro accounts; one per person.
- Do not buy views/followers to "prime" the accounts.
- Do not post the same edit twice to test hooks; generate variants and choose one before posting.
- Do not remove `#ad`. Vyro treats it as a material term.
- Do not automate Vyro submissions. You said you will handle them; keep it manual.
