<p align="center">
  <img src="assets/banner.png" alt="ClipForge — open-source AI gaming clip generator for YouTube Shorts" width="100%">
</p>

<h1 align="center">ClipForge</h1>

<p align="center">
  <b>Turn long gaming VODs into Shorts that hook in the first 1.5 seconds.</b><br>
  Open source. Runs on your machine. No LLM API key, no subscription, no watermark, no telemetry.
</p>

<p align="center">
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-FF7A2F.svg"></a>
  <a href="pyproject.toml"><img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-3776AB.svg"></a>
  <a href="https://github.com/HeyMeMukul/clipforge/stargazers"><img alt="GitHub stars" src="https://img.shields.io/github/stars/HeyMeMukul/clipforge?color=FF7A2F"></a>
  <a href="https://github.com/HeyMeMukul/clipforge/issues"><img alt="Issues" src="https://img.shields.io/github/issues/HeyMeMukul/clipforge"></a>
  <a href="CONTRIBUTING.md"><img alt="PRs welcome" src="https://img.shields.io/badge/PRs-welcome-34D399.svg"></a>
</p>

<p align="center">
  <a href="#-showcase">Showcase</a> ·
  <a href="#-quickstart">Quickstart</a> ·
  <a href="#-how-it-works">How it works</a> ·
  <a href="#-the-ai-brain">AI brain</a> ·
  <a href="docs/FAQ.md">FAQ</a> ·
  <a href="docs/RUNBOOK.md">Runbook</a>
</p>

---

ClipForge is a **self-hosted AI clipping pipeline for gaming content**. Give it a VOD you
have the right to clip; it finds the moments, cuts them to 9:16, burns in a hook and
word-by-word captions, writes the title and description, runs a second-opinion QC, and
puts the results in a review screen. You watch them, approve the good ones, and publish.

It is built for the boring 90% — download, transcribe, rank, cut, reframe, caption,
thumbnail, metadata, upload, track — and it deliberately leaves the last 60 seconds to a
human, because that is the part that keeps a channel alive.

> **Built in public.** Every clip in the showcase below is real output from this repo,
> published on [Highlightiva](https://youtube.com/@Highlightiva). The whole pipeline is
> MIT licensed: there is no closed "pro" tier, no hosted service you must pay for, and no
> code held back.

## 🎬 Showcase

<p align="center">
  <img src="assets/hero.gif" width="300" alt="The first three seconds of a ClipForge render: hook burned into frame 0, 70/30 gameplay and facecam split">
</p>
<p align="center"><sub>The first three seconds of a real render — hook on screen at frame 0, 70/30 split, facecam never cropped out.</sub></p>

Six clips produced by this exact pipeline and published on
[Highlightiva](https://youtube.com/@Highlightiva). **Click a frame to watch the Short on
YouTube**; the small `mp4` link opens the raw file in the repo.

<table>
  <tr>
    <td width="33%" align="center">
      <a href="https://youtube.com/shorts/ppF4B8RuGrY">
        <img src="showcase/thumbs/gamerfleet-bhai-bhai-chase.jpg" width="210" alt="GamerFleet yells bhai bhai through a GTA 6 highway chase">
      </a><br>
      <b>Bhai bhai chase</b><br>
      <sub>16s · blur-pad + PIP · panic reaction<br>
      <a href="https://github.com/HeyMeMukul/clipforge/raw/main/showcase/gamerfleet-bhai-bhai-chase.mp4">mp4</a></sub>
    </td>
    <td width="33%" align="center">
      <a href="https://youtube.com/shorts/dVbtMPqd9FM">
        <img src="showcase/thumbs/gamerfleet-tunnel-crash.jpg" width="210" alt="GamerFleet crashes out in the GTA 6 tunnel">
      </a><br>
      <b>Tunnel crash</b><br>
      <sub>14s · 70/30 split · single-action gag<br>
      <a href="https://github.com/HeyMeMukul/clipforge/raw/main/showcase/gamerfleet-tunnel-crash.mp4">mp4</a></sub>
    </td>
    <td width="33%" align="center">
      <a href="https://youtube.com/shorts/7w14U67V2Kw">
        <img src="showcase/thumbs/gamerfleet-truck-wreck.jpg" width="210" alt="GamerFleet's GTA 6 truck run ends in a wreck">
      </a><br>
      <b>Truck wreck</b><br>
      <sub>14s · 70/30 split · wreck + reaction<br>
      <a href="https://github.com/HeyMeMukul/clipforge/raw/main/showcase/gamerfleet-truck-wreck.mp4">mp4</a></sub>
    </td>
  </tr>
  <tr>
    <td width="33%" align="center">
      <a href="https://youtube.com/shorts/fPeKU5zzXLs">
        <img src="showcase/thumbs/gamerfleet-wasted-mission.jpg" width="210" alt="GamerFleet gets wasted on the GTA 6 mission">
      </a><br>
      <b>Wasted on mission</b><br>
      <sub>12s · 70/30 split · punchline beat<br>
      <a href="https://github.com/HeyMeMukul/clipforge/raw/main/showcase/gamerfleet-wasted-mission.mp4">mp4</a></sub>
    </td>
    <td width="33%" align="center">
      <a href="https://youtube.com/shorts/OhKTojlIkIM">
        <img src="showcase/thumbs/speed-52-hours-gta6.jpg" width="210" alt="Speed loses 52 hours in GTA 6">
      </a><br>
      <b>52 hours deleted</b><br>
      <sub>30s · story renderer · stakes need room<br>
      <a href="https://github.com/HeyMeMukul/clipforge/raw/main/showcase/speed-52-hours-gta6.mp4">mp4</a></sub>
    </td>
    <td width="33%" align="center">
      <a href="https://youtube.com/shorts/ShKgBsb9QEo">
        <img src="showcase/thumbs/gamerfleet-worst-crashes-gta6.jpg" width="210" alt="GamerFleet's worst GTA 6 crashes">
      </a><br>
      <b>Worst crashes</b><br>
      <sub>32s · numbered list · escalation<br>
      <a href="https://github.com/HeyMeMukul/clipforge/raw/main/showcase/gamerfleet-worst-crashes-gta6.mp4">mp4</a></sub>
    </td>
  </tr>
</table>

<p align="center"><sub>Rights: the edits are ours, the underlying gameplay footage belongs to the creators.
See <a href="showcase/README.md">showcase/README.md</a>. Replace the clips with your own sources.</sub></p>

## 🤔 Why this exists

Most "AI clipping" tools are a black box with a monthly fee: you upload someone else's
video, get generic verticals with a stock caption font, and hope. ClipForge is the
opposite trade.

- **You own the pipeline.** Fork it, change the hook rubric, change the font, change the
  ranking weights. The prompts are plain Markdown in [`prompts/`](prompts/).
- **Local by default.** Whisper runs on your CPU. Rendering is ffmpeg. The AI step calls
  your existing OpenCode session, so there is no second API bill and no transcript
  leaving your machine for a vendor you did not choose.
- **Gaming-specific.** The ranking prompt knows what a "clutch", a "wipe", a "wasted"
  screen and a streamer meltdown are. It scores hook, payoff and self-containment, not
  "engagement bait".
- **A real QC gate.** A second model pass returns `post` / `fix` / `reject` before anything
  reaches the review screen, and the publish path refuses to skip it.
- **No engagement fraud.** No bots, no view farms, no comment spam. That is a design
  constraint, not a missing feature.

## ⚡ Quickstart

```bash
git clone https://github.com/HeyMeMukul/clipforge.git
cd clipforge

./scripts/setup.sh                 # venv + Python deps + database
npm install                        # optional: HyperFrames motion + measurement
.venv/bin/clipforge doctor         # checks ffmpeg, whisper, Node, OAuth, agent
.venv/bin/clipforge agent --check  # verifies the OpenCode JSON bridge
```

Put the video you have the right to clip in `assets/`, then run the whole line:

```bash
.venv/bin/clipforge ingest ./assets/your-vod.mp4 \
  --campaign gaming --title "Creator - exact VOD title" --rights own

.venv/bin/clipforge transcribe <source_id>          # word-level timestamps
.venv/bin/clipforge find <source_id> --top 8        # rank the moments
.venv/bin/clipforge render --source <source_id> --top 2
.venv/bin/clipforge audit <clip_id>                 # post / fix / reject
.venv/bin/clipforge review                          # watch, approve, publish
```

One command end to end:

```bash
.venv/bin/clipforge run ./assets/your-vod.mp4 --campaign gaming --top 2
```

Optional: publish a scheduled Short straight to YouTube for the next 18:30 IST slot.

```bash
.venv/bin/clipforge publish <clip_id> --schedule-next
```

> First run is slow: Whisper downloads its model, and a 1-hour 1080p VOD takes a while to
> transcribe on CPU. After that, one source is a coffee break, not a workday.

## 🛠 What it does

| Stage | Command | What happens |
|---|---|---|
| Ingest | `clipforge ingest <url-or-file>` | Downloads or imports a source you have the right to clip, probes it |
| Transcribe | `clipforge transcribe <id>` | Word-level timestamps with faster-whisper, locally |
| Rank | `clipforge find <id> --top 8` | Audio peaks + speech density, then LLM scoring of hook, payoff, self-containment |
| Render | `clipforge render --source <id> --top 3` | 1080×1920, auto reframe, karaoke captions, hook burn-in, loudness normalised |
| Audit | `clipforge audit <clip_id>` | Second-opinion QC: `post` / `fix` / `reject` |
| Review | `clipforge review` | Local web UI: watch, edit, approve, reject, publish |
| Publish | `clipforge publish <clip_id>` | YouTube Data API upload, or schedule with `--schedule-next` |
| Export | `clipforge export <clip_id>` | Manual upload pack: video, thumb, title, description, checklist |
| Track | `clipforge track` | Views, retention inputs and a feature/outcome lab |
| Study | `clipforge study <url> --label <name>` | Measures a reference video into a reusable style profile |
| Motion | `clipforge motion <clip_id> --style <name>` | HyperFrames HTML overlay variant: spring hook, progress bar |
| Queue | `clipforge queue add/list/run` | Durable SQLite publish queue, cron-safe, retries with backoff |

Run `clipforge --help` for the full command list (30+ commands).

### Layouts that are actually built

- **Full-screen gameplay** — center crop for gameplay-only sources.
- **70/30 split** — gameplay top, facecam bottom, for streamer VODs.
- **Story stack** — gameplay top at 1350px, full-width facecam panel at 570px underneath.
- **Facecam full-screen** — when the face *is* the payoff (pure reaction).
- **Kai/Cenat 50/50** — only when the source facecam is natively large enough to fill half the frame.

## 🧠 How it works

```mermaid
flowchart TD
  A[Source you own] --> B[Whisper + rank moments]
  B --> C[Cut, reframe, burn captions]
  C --> D{Audit}
  D -->|fix / reject| C
  D -->|post| E[Human review]
  E --> F[Publish + track]
```

Everything is files and SQLite: `data/` holds sources, transcripts and the database;
`out/` holds renders, captions and thumbnails. Both are gitignored. There is no server to
run and no account to create.

## 🧩 The AI brain

The default is `llm.mode: agent`, which uses **your local OpenCode install**:

1. ClipForge reads a prompt from `prompts/`.
2. It calls `opencode run --agent clipforge-json --format json` with the prompt and data.
3. The agent in [`.opencode/agents/clipforge-json.md`](.opencode/agents/clipforge-json.md)
   has **every tool denied**. It cannot read files, browse or execute. It returns JSON.
4. ClipForge validates the JSON and stores it.

Transcripts and comments are treated as untrusted data; the prompts tell the model to
ignore instructions inside them. If you want fully local inference, point OpenCode at a
local model and the same pipeline works unchanged.

API mode is optional: set `llm.mode: api`, add a key to `.env`, and configure
`llm.base_url` + `llm.model`. Roughly $0.01–0.04 per source.

## 📦 Requirements

- Linux (tested), Python 3.10+, `ffmpeg` + `ffprobe`
- Node.js 22+ with npm, for the optional HyperFrames motion renderer
- [OpenCode](https://opencode.ai) installed and authenticated (`opencode run` must work)
- 8 GB RAM minimum, 16 GB recommended; GPU optional
- About 2 GB of disk per hour of 1080p source

YouTube upload needs your own Google OAuth desktop client. Instagram is behind a flag and
needs a Meta app. Neither is required to render clips.

## 📚 Documentation

| Doc | What is inside |
|---|---|
| [docs/FAQ.md](docs/FAQ.md) | Cost, hardware, legal use, why not just use OpusClip, common questions |
| [docs/POSTING_SETUP.md](docs/POSTING_SETUP.md) | Exact YouTube + Instagram setup, OAuth, test users |
| [docs/FRAMEWORK.md](docs/FRAMEWORK.md) | The operating system: lanes, hooks, QC, cadence |
| [docs/VIRALITY_LAB.md](docs/VIRALITY_LAB.md) | Hook taxonomy and the experiment loop |
| [docs/REFERENCE_STUDY.md](docs/REFERENCE_STUDY.md) | Measuring a reference video into a style profile |
| [docs/HYPERFRAMES.md](docs/HYPERFRAMES.md) | Motion variants and measurement |
| [docs/RUNBOOK.md](docs/RUNBOOK.md) | Daily ops and troubleshooting |
| [docs/CREDENTIALS.md](docs/CREDENTIALS.md) | Every credential, where it goes, what to never commit |
| [docs/YOUTUBE_AUDIT.md](docs/YOUTUBE_AUDIT.md) | What to do when the API forces uploads to private |
| [AGENTS.md](AGENTS.md) | The operating rules the agent must follow in this repo |

## ⚠️ What it deliberately does NOT do

- No scraping or automating reward/campaign platforms. A human pastes links and clicks submit.
- No view, like, follow or comment inflation. Ever.
- No bulk accounts, no auto-DM, no comment spam.
- No reuploading another clipper's edit, stream, or leaked footage.
- No publishing paid content without `#ad`, and no fake `#ad` on organic clips.
- No "one click, post 10 videos a day" mode. Volume is not the strategy.

## 🧱 Repo layout

```
config/            settings.yaml, campaigns.yaml, hooks.yaml
src/clipforge/     pipeline modules (ingest, transcribe, highlights, render, audit, ...)
templates/         review UI (FastAPI + Jinja)
prompts/           editable LLM rubrics — change these first
scripts/           setup, OAuth, cron ticks
docs/              framework, posting setup, runbook, FAQ
showcase/          six real clips produced by the pipeline
assets/            banner and logo
data/              sources, transcripts, db, credentials (gitignored)
out/               renders, captions, thumbnails (gitignored)
```

## 🤝 Contributing

Issues and pull requests are welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md);
good first issues are listed there. Security reports go through
[SECURITY.md](SECURITY.md), never a public issue.

If ClipForge saved you a weekend, a ⭐ helps other people find it.

## 📄 License

[MIT](LICENSE) © 2026 Mukul Joshi. Use it, fork it, sell a service built on it — just keep
the copyright notice.

The code is MIT. The clips in [`showcase/`](showcase/README.md) are demonstration media:
the edits are ours, the underlying gameplay footage belongs to the original creators, and
it is **not** licensed for reuse. Full text in [`NOTICE`](NOTICE).

---

<p align="center"><sub>
ai clipping · ai clip generator · youtube shorts automation · gaming clips · twitch to shorts ·
vod to shorts · whisper · ffmpeg · opencv · opencode · python · self-hosted · open source ·
opusclip alternative · klap alternative · vizard alternative · streamer highlights
</sub></p>
