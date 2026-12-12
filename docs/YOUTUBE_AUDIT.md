# YouTube API uploads are private until the project is audited

## What we observed

We tested twice with the real channel:

| Requested | Actual | Result |
|---|---|---|
| `private` | `private` | works |
| `unlisted` | **`private`** | forced downgrade |

The credentials are valid, the channel is connected, and analytics works. The block is Google's
rule: **projects that have not passed the YouTube API compliance audit can only upload private
videos.** A private video cannot be shared, so API uploads are not usable for publishing until the
audit clears.

This is not a ClipForge bug and there is no code switch that bypasses it.

## What still works

- `clipforge export <clip_id>` creates a manual upload pack.
- You upload in YouTube Studio.
- `clipforge attach <clip_id> <url>` links the manual upload to the pipeline.
- `clipforge track` pulls views, retention, shares, and subscribers for it.
- `clipforge lab` and `clipforge coach` keep working.

So the business does not stop. Only the final "press upload" step becomes manual for now.

## Recommended path: manual now, audit in parallel

### 1. Export the pack

```bash
.venv/bin/clipforge export <clip_id>
```

You get:

```
out/<campaign>/clip_XXXX_post/
  video.mp4          <- upload this
  thumbnail.jpg      <- set as thumbnail
  title.txt          <- paste as title
  description.txt    <- paste as description (#ad already included)
  hashtags.txt
  metadata.json
  submission.txt     <- checklist
```

### 2. Upload in YouTube Studio

1. <https://studio.youtube.com> -> **Create -> Upload videos**.
2. Select `video.mp4`.
3. Paste the title and description from the pack.
4. Audience: **Not made for kids**.
5. Visibility: **Public** (or **Unlisted** for the first test).
6. Upload `thumbnail.jpg`.
7. Publish, copy the URL.

### 3. Attach it back to the pipeline

```bash
.venv/bin/clipforge attach <clip_id> https://youtube.com/shorts/VIDEO_ID
.venv/bin/clipforge track
```

Now the clip is in the metrics/lab loop.

## Request the audit

1. Open the quota page for your project:

   <https://console.cloud.google.com/apis/api/youtube.googleapis.com/quotas?project=your-youtube-project>

2. Look for the **YouTube API Services - Audit and Quota Extension Form** link. If it is not there,
   use <https://support.google.com/youtube/contact/yt_api_form>.

3. Fill it honestly. For a personal clipping tool, use something close to:

   > I operate a single YouTube channel (HIGHLIGHTIVA). I use the YouTube Data API only to upload
   > original short-form clips that I create from campaign-provided source material, and to read
   > analytics for my own channel. There are no public users, no multi-tenant access, no scraping,
   > no data resale, and no third-party access. I am requesting the upload restriction be lifted so
   > my own uploads can be public.

4. Include:
   - project number (`your-youtube-project` project),
   - the channel URL,
   - 2-3 screenshots of the tool (review UI, export pack, channel),
   - how you store data (local SQLite, credentials on your machine),
   - a privacy policy and terms URL if the form requires them.

5. Submit **once**. Duplicate submissions slow it down.

Timeline: usually days to a few weeks. There is no guaranteed approval. Do not plan revenue around
the audit date.

### If the form asks for a privacy policy / terms URL

You need a public URL, not a file. The cheapest path is a one-page GitHub Pages or Cloudflare Pages
site with:

- what data you collect (your own channel analytics, local credentials),
- that you do not sell or share data,
- how to contact you (`your.channel@gmail.com`),
- a deletion request path.

Keep it short and true. Do not copy a template that claims things you do not do.

## Optional: an approved scheduler

If you want automated publishing before the audit, a third-party scheduler with its own approved
YouTube integration (Buffer, Metricool, Publer, Later, etc.) can upload the exported `video.mp4`.
That is another website, and some compress or limit Shorts. It is a bridge, not the end state.

## What not to do

- Do not automate YouTube Studio with a browser bot. It violates the terms and can strike the
  channel.
- Do not create multiple Cloud projects to get more "fresh" uploads; the restriction follows the
  channel/project and looks like evasion.
- Do not re-upload the same private test video repeatedly.
- Do not buy views or use engagement pods to compensate.
- Do not remove `#ad`.

## Bottom line

- **Now:** render -> export -> manual Studio upload -> attach -> track -> Vyro submit.
- **After audit:** render -> review -> `clipforge publish --platform youtube` -> track -> Vyro submit.

The only step that changes is the upload. Everything else is already automated.
