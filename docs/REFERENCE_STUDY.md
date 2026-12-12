# Reference study: learn the formula, not the file

Viral videos are useful evidence. The useful part is **form**: where the hook lands, how fast it
cuts, how long it holds, how captions sit, what the audio does, how the loop closes. The useless and
dangerous part is the file itself.

This workflow extracts the form into a measurable style profile, then applies it to **our own
licensed campaign footage**. It is the free, local alternative to a frame-for-frame rebuild.

## The boundary (read this before using it)

Do **not**:

- reupload the reference, or any edit of it;
- reuse its footage, music, voice, jokes, script lines, or creator identity;
- rebuild it frame for frame and post that;
- copy its title, description, or caption text verbatim;
- claim the style came from nowhere when a campaign asks for original edits.

This is not only a copyright issue. The active campaign briefs in `config/campaigns.yaml` forbid
reuploads of another clipper's edit, and YouTube's reused-content policy demonetises channels that
are built on other people's footage. A strike costs more than any single clip earns.

Do:

- copy pacing, shot rhythm, hook shape, caption scale, palette, and motion accents;
- write an original hook and edit from the campaign source;
- use a reference you have the right to use: a campaign asset, your own footage, or a file obtained
  lawfully. Do not scrape or download a third party's video against its platform's terms;
- keep the campaign's must-do / must-not rules above the style profile (the profile cannot override
  `#ad`, a required hook keyword, or a no-logo rule).

## Workflow

```bash
# 1. measure a reference (URL or local file) into a style profile
.venv/bin/clipforge study ./references/viral-example.mp4 --label fast-confession

# 2. read the summary and the artifacts
.venv/bin/clipforge style fast-confession
#    data/references/fast-confession/sheet.jpg       <- 12 frames across the video
#    data/references/fast-confession/hook_strip.jpg  <- first 3 s at 4 fps
#    data/references/fast-confession/study.md        <- human-readable read
#    data/references/fast-confession/timeline.json   <- raw measurements
#    data/references/fast-confession/style_dna.json  <- the profile

# 3. run the pipeline against the campaign, with the style applied
.venv/bin/clipforge run ./assets/episode.mp4 --campaign scrubs-humorous --top 3 \
  --style fast-confession

# 4. render a HyperFrames motion variant in the same style
.venv/bin/clipforge motion <clip_id> --style fast-confession

# 5. measure whether the style actually worked, after ~10 posts
.venv/bin/clipforge lab
```

`study` costs no API money: it uses the local OpenCode JSON agent for the read, and ffmpeg /
HyperFrames for the measurements. The transcript is cached in the reference folder, so re-runs skip
Whisper.

## What is measured

| Signal | Source | Why it matters |
|---|---|---|
| Duration, aspect, fps, frames | `hyperframes measure probe` (ffprobe fallback) | Sets the render canvas and length |
| Every hard cut, shot list, median shot | `hyperframes measure cuts` | Pacing is the most copyable part of a viral edit |
| Cut count in the first 3 s and 5 s | derived | Tells you whether the hook is a cold open or a fast tease |
| Sound onsets, strong accents, BPM | `hyperframes measure events --map` | Shows whether the edit is cut to sound |
| Transcript, words/minute, first sentence | faster-whisper | Hook archetype and speech density |
| Dominant + accent colours | OpenCV k-means on sampled frames | Palette for captions and motion accents |
| Lower-band vs middle-band motion | ffmpeg raw frames + numpy | Weak evidence of burned-in captions |
| Luma, contrast, saturation, warmth | `hyperframes measure look` | Look floor/ceiling for the render |

The caption-band signal is deliberately a **hypothesis**: footage motion and camera moves also change
the lower band. `style_dna.json` stores it as data, not as a fact, and the prompt requires the model
to say "unknown" when the measurement does not support a claim.

## The DNA file

```jsonc
{
  "label": "fast-confession",
  "source": { "duration_s": 31.2, "width": 1080, "height": 1920, "fps": 30 },
  "format": {
    "shots": 18, "cuts_per_10s": 5.4, "median_shot_s": 1.35,
    "first_3s": "2 cuts in the first 3s", "pacing": "fast"
  },
  "audio": { "onsets_per_10s": 9.2, "strong_onsets_per_10s": 3.1, "bpm": null },
  "text": { "words_per_minute": 168, "first_sentence": "..." },
  "visual": { "palette": { "dominant": ["#..."], "accents": ["#..."] },
              "caption_band": { "bottom_vs_middle": 1.8, "caption_band_hypothesis": true } },
  "analysis": {
    "hook_archetype": "first-person confession",
    "opening_move": "...",
    "retention_devices": ["..."],
    "confidence": 0.7
  },
  "recipe": {
    "max_duration_s": 32, "min_duration_s": 16,
    "caption_size": 84, "hook_size": 96, "caption_uppercase": true,
    "reframe": "auto",
    "motion": { "accent": "#FFE600", "words_per_group": 2,
                "hook_animation": "pop", "progress_bar": true }
  }
}
```

`recipe` is the only part that touches the pipeline. Bounds are enforced in `styles.py`:

| Recipe key | Becomes | Bounds |
|---|---|---|
| `max_duration_s` | `render.max_duration` (window builder) | 8-60 |
| `min_duration_s` | `render.min_duration` | 6-40 |
| `caption_size` | burned caption / HTML caption size | 52-112 |
| `hook_size` | hook size | 56-120 |
| `caption_uppercase` | caption case | bool |
| `reframe` | layout preference (`auto` lets the ranker choose) | auto/face/blur/center/split |
| `motion.accent` | motion hook, active word, progress bar | `#RRGGBB` |
| `motion.words_per_group` | HTML caption grouping | 1-6 |
| `motion.hook_animation` | `pop`, `slide`, `none` | enum |
| `motion.progress_bar` | thin top bar | bool |

A campaign's explicit `reframe` (for example TV/film `blur`) still wins over the style profile. That
is intentional: the brief is a contract, the style is a preference.

## Improving the read by hand

The unattended `study` run is honest but blind: the JSON agent has no tools and cannot see. If you are
using an agent that can view images (Claude Code, Codex, OpenCode with a vision model), open
`sheet.jpg` and `hook_strip.jpg`, then refine `style_dna.json`:

- caption treatment (case, weight, outline, position, highlight colour);
- hook layout (lines, accent word, top vs centre);
- whether the cuts are on speech or on sound;
- any overlay, zoom punch, or pattern interrupt the frame strip shows.

Keep the measured fields untouched. Update `analysis` and only the supported `recipe` keys. Then:

```bash
.venv/bin/clipforge style fast-confession --validate
```

That is what `.opencode/skills/reverse-any-video/` walks an agent through.

## Limits

- The reference is **not** rebuilt. There is no frame-exact diff, and the original file is never
  played inside our output.
- Speech is transcribed locally; music-only references give no hook archetype. The DNA says so.
- A 3-minute reference is fully measured. On longer files, sound events are capped to the first 90 s
  (over 2 minutes) and the cut scan to the first 3 minutes (over 5 minutes), so a two-hour source
  does not take as long as the source itself.
- Style transfer is a prior, not a guarantee. `clipforge lab` judges it against our own outcomes
  after ~10 posts. A style that wins for someone else's audience can lose for ours.
