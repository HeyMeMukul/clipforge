# Credentials & setup

Do these in order. Total hands-on time: about 60-90 minutes, plus waiting on Meta/TikTok review.

## 1. Vyro creator account (15 min + review)

1. Sign up at <https://app.vyro.com/sign-up>. You must be 18+.
2. **One account per person/email.** Do not create multiple accounts or identities; that is a
   termination offence in the Creator Terms.
3. Connect the YouTube account you will post from (OAuth).
4. Complete Stripe or PayPal onboarding for payouts. Minimum withdrawal is $10, once per week.
5. Join a campaign and copy the **full brief** (pay rate, must-do, must-not, platforms, minimum
   views, disclosure) into `config/campaigns.yaml`.

## 2. Google account + YouTube channel (20 min)

1. Create the new Gmail. Turn on 2FA immediately.
2. Create a channel with a clear name, handle, avatar, and banner. Pick one niche and stay on it.
3. Do not buy subscribers or views. Do not sub4sub.

## 3. Google Cloud + YouTube API (25 min)

1. <https://console.cloud.google.com> -> create a project, e.g. `clipforge`.
2. **APIs & Services -> Library**: enable **YouTube Data API v3** and **YouTube Analytics API**.
   The Analytics API supplies average view duration/percentage, shares, and subscribers gained.
   Clips still publish without it; the lab just has less signal.
3. **OAuth consent screen**: External -> Testing -> add your Gmail as a test user.
4. **Credentials -> Create credentials -> OAuth client ID -> Desktop app**.
5. Download the JSON and save it exactly as:

   ```
   data/credentials/client_secret.json
   ```

6. Authorise once:

   ```bash
   .venv/bin/python scripts/youtube_oauth.py
   ```

   This writes `data/credentials/youtube_token.json`. Never commit either file.

**Important:** projects that have not completed Google's YouTube API compliance audit can have
API uploads locked to `private`. If your uploads come out private, either request the audit or
upload manually until it clears. Test with one unlisted video first.

## 4. AI brain: your local OpenCode (0 min, no key)

The default pipeline does **not** use an API key. It calls your local OpenCode:

```bash
opencode run --agent clipforge-json --format json "..."
```

The agent is defined in `.opencode/agents/clipforge-json.md` and has **all tools denied**. It can
only return JSON. Verify it:

```bash
.venv/bin/clipforge agent --check
```

You should see `{'ok': True, 'engine': 'clipforge-agent'}`.

To pin a specific model, set `agent.model` in `config/settings.yaml` (`provider/model#variant`).
The project default is `opencode-go/deepseek-v4.1-flash#max` (Go plan, max effort, cost 0). Each
pipeline task is one `opencode run` call.

### Optional API fallback

If you ever want to run without OpenCode, set `llm.mode: api`, add a key to `.env`, and configure
`llm.base_url` + `llm.model`. Any OpenAI-compatible endpoint works (OpenAI, OpenRouter, DeepSeek).
The prompts and validation are identical.

## 5. Instagram Reels (phase 2, 1-2 hours + review days)

The exact step-by-step for HIGHLIGHTIVA is in `docs/POSTING_SETUP.md` (Part B). Quick summary:

1. Convert the Instagram account to **Creator/Business**.
2. Create/link a Facebook Page.
3. <https://developers.facebook.com> -> create an app -> add **Instagram Graph API**.
4. Generate a long-lived token with:
   `instagram_basic`, `instagram_content_publish`, `pages_show_list`,
   `pages_read_engagement`, `business_management`.
5. Resolve your IG user id:
   `GET /me/accounts` -> page id -> `GET /{page-id}?fields=instagram_business_account`.
6. Add to `.env`:

   ```
   IG_USER_ID=1784...
   META_ACCESS_TOKEN=EAAG...
   ```

7. Set `publish.instagram.enabled: true`.

Until the app passes review, only users with a role on the app can publish. Plan for days, not
minutes. The adapter uses Meta's resumable Reels upload; if your app/version rejects it, host the
MP4 on S3/R2 and pass a public `video_url` instead.

## 6. TikTok (phase 3)

<https://developers.tiktok.com> -> Content Posting API -> request audit. Unaudited apps can only
post private/self-only videos. Until approved, upload manually. Do not use unofficial posting
bots; that is a fast route to a shadowban.

## Security rules

- `.env` and `data/credentials/*` are gitignored. Keep it that way.
- Never paste tokens into Discord, screenshots, or a chat.
- Use 2FA on Google, Meta, TikTok, and Vyro.
- If a token leaks, revoke it in the provider console and re-run OAuth.

## What I need from you to finish the setup

1. Nothing for the AI: OpenCode is already authenticated. Tell me if you want a specific agent model.
2. `data/credentials/client_secret.json` from step 3.
3. The exact campaign brief you are joining (copy-paste, or run `clipforge brief`).
4. Channel name + handle + niche.
5. Confirmation that you will do the 60-second review before every post.
