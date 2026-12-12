# FAQ

Short answers to the questions that come up before someone clones the repo.

## Is ClipForge free?

Yes. The whole thing is [MIT licensed](../LICENSE). There is no paid tier, no licence key,
no watermark and no usage limit. You can fork it, change it, and even sell a service built
on it, as long as you keep the copyright notice.

## Do I need an LLM API key?

No. The default `llm.mode: agent` uses your local [OpenCode](https://opencode.ai) session.
ClipForge shells out to `opencode run` with a JSON-only agent that has every tool denied,
so it can only return structured JSON. If you prefer a hosted model, set `llm.mode: api`
and add a key — that is optional.

## What does it cost to run?

- Whisper: local, $0.
- Ranking and metadata: $0 on your existing OpenCode plan. API mode is roughly
  $0.01–0.04 per source.
- YouTube Data API: free, 10,000 quota units a day. One upload costs 1,600, so about six
  uploads a day maximum — far more than a sane posting cadence.
- Disk: about 2 GB per hour of 1080p source.

## Is this an OpusClip / Klap / Vizard alternative?

It solves the same first problem — long video in, short verticals out — with a different
trade:

| | Hosted clippers | ClipForge |
|---|---|---|
| Where the transcript goes | Their servers | Your machine |
| Cost model | Monthly subscription + minutes | Your hardware, $0 marginal |
| Customisation | Preset styles | Edit the prompts, fonts, weights, layouts |
| Gaming heuristics | Generic "virality" score | Hook / payoff / self-containment for gameplay |
| Output | Fixed template | 70/30, story stack, facecam, 50/50, full-screen |
| Human gate | Optional | Required by design |
| Source code | Closed | MIT |

If you want a browser upload button and zero setup, a hosted tool is the better fit.
ClipForge is for people who want to own the pipeline and tune it.

## What hardware do I need?

Any modern Linux machine. 8 GB RAM minimum, 16 GB comfortable. A GPU is optional; the
default Whisper `small` model runs on CPU at roughly real time. 1080p rendering is ffmpeg
bound and will use every core you give it.

## Does it work on macOS or Windows?

It is developed and tested on Linux. The Python code is portable and the ffmpeg commands
are standard, but the shell scripts (`scripts/*.sh`), cron ticks and font paths assume
Linux. macOS mostly works if you install `ffmpeg` and DejaVu fonts. Windows needs WSL;
native Windows is untested.

## Can I use it for Twitch, Kick or YouTube VODs?

Yes, if you have the right to clip the footage: your own stream, a creator who explicitly
allows clipping, or official publisher assets. `clipforge ingest` accepts a local file or
a URL. Do not use it on reuploaded streams, leaked footage, or another clipper's edit.

## Will this get my channel banned?

Not by itself. The pipeline has no engagement automation, no bots, no spam, and no
platform terms to break. What gets channels banned is uploading low-quality spam, faking
disclosure, or reuploading content you do not own. ClipForge refuses to skip the audit and
never publishes without a human approving the clip.

## Can it post automatically?

It can upload on a schedule through the official YouTube Data API
(`clipforge publish --schedule-next`), and there is a durable queue for unattended posting.
The review gate still exists: a clip must be approved by a person first. There is no mode
that renders and posts without review.

## Why only one post per day?

Because the goal is a channel people follow, not a feed people mute. The default workflow
targets one Short a day in the same time slot, and two at the absolute maximum. Volume
without a hook is how clipping channels die.

## Does it handle Hindi, Hinglish or mixed-language streams?

Yes. Whisper auto-detects language by default (`whisper.language: null`). For Hinglish
gaming streams, the pipeline re-transcribes short clip windows with `large-v3` and a
language prompt, which is noticeably better on code-switched reactions. Set
`whisper.window_prompt` to your stream's flavour.

## How long does one VOD take?

Transcription is the slow part: with the `small` model on CPU it is roughly real time, so a
three-hour VOD is a long lunch. Ranking, cutting and rendering two clips takes a couple of
minutes after that. Use `tiny`/`base` while iterating, and `large-v3` only for the final
window re-transcription.

## Why did the audit say `fix` or `reject`?

The audit is a second model pass looking for a missing payoff, a setup-only opening, a
duplicate of something already posted, a caption that covers the action, or a
rights/disclosure problem. `fix` means the idea is usable but the cut or metadata needs
work. `reject` means it should not be posted. You can override with `--force`, but watch
the clip first and be honest about why.

## Do I need YouTube API access to use this?

No. Rendering works without any Google account. For publishing you need a Google Cloud
project with the YouTube Data API enabled and a desktop OAuth client. Until that project
passes YouTube's compliance audit, API uploads can be forced to private — in that case use
`clipforge export` and upload manually, then `clipforge attach` the URL. See
[YOUTUBE_AUDIT.md](YOUTUBE_AUDIT.md).

## Can I change the captions, hooks or colours?

Yes, and you should. The hook rubric is in [`prompts/highlights_gaming.md`](../prompts/highlights_gaming.md),
the metadata rules in [`prompts/metadata_gaming.md`](../prompts/metadata_gaming.md), and the
visual defaults in `config/settings.yaml` (`caption_font`, `caption_size`, `hook_size`,
`hook_top`). The HyperFrames path in `templates/` and `.hyperframes/` is HTML/CSS, so
spring animations and progress bars are editable like a web page.

## Does it phone home?

No telemetry. ClipForge sets `HYPERFRAMES_NO_TELEMETRY=1` and `DO_NOT_TRACK=1` for the
optional motion renderer. The only outbound calls are the ones you trigger: downloading a
source URL, your LLM provider if you chose API mode, and the platform you publish to.

## Can I run it on a server or in Docker?

Yes, though there is no official image yet. It is a CLI plus a local web UI on
`127.0.0.1`; run it under a systemd unit or a container with `ffmpeg` installed. Do not
expose the review UI to the internet without putting authentication in front of it — it
has no login by design.

## Where do the showcase clips come from?

They are real clips published on [Highlightiva](https://youtube.com/@Highlightiva),
produced by this pipeline. The edits are ours; the gameplay footage belongs to the
creators. They are demonstration media, not MIT-licensed assets. Details in
[`showcase/README.md`](../showcase/README.md).

## Something is broken. What do I paste in the issue?

`clipforge doctor`, the exact command, the full traceback, and the matching
`data/agent_tasks/*.stderr.txt` if the AI step failed. Never paste tokens or a source you
do not own. The [bug template](../.github/ISSUE_TEMPLATE/bug_report.yml) has the fields.
