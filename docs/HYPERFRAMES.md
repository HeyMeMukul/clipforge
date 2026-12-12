# HyperFrames in ClipForge

[HyperFrames](https://github.com/heygen-com/hyperframes) (Apache-2.0) renders an HTML composition to
MP4 by seeking a paused timeline in headless Chrome, frame by frame. ClipForge uses it for one job:
**motion variants** of clips we already cut and reviewed. The ffmpeg path stays the default because
it is faster and simpler; the HyperFrames path is for clips that need motion the ASS renderer cannot
do (spring-in hooks, word-timed HTML captions, progress bars, palette accents).

## Install

The CLI is a normal project dependency, pinned in `package.json`:

```bash
npm install                 # once, in the repo root
npx hyperframes --version   # 0.9.86
.venv/bin/clipforge doctor  # shows Node + HyperFrames
```

HyperFrames uses the system Chrome build (`/usr/bin/google-chrome` here). Rendering runs on CPU
because this machine's user cannot access the render group; a 37 s clip takes about 2 minutes.
That is acceptable for a human-reviewed variant, not for bulk draft renders.

## Motion clips

```bash
# render a motion variant of an approved/draft clip
.venv/bin/clipforge motion 4
.venv/bin/clipforge motion 4 --style viral-teardown --quality looks

# review both versions in the local UI
.venv/bin/clipforge review

# publish the motion version instead of the captioned version
.venv/bin/clipforge publish 4 --platform youtube --variant motion
.venv/bin/clipforge export 4 --variant motion
```

What `motion` does:

1. `render.base_render` re-cuts the candidate with the same reframe plan (face/blur/split/center)
   and loudness normalisation, but **without** burned captions or the hook. This is the clean plate.
2. `motion.py` writes a HyperFrames project at `data/hyperframes/clip_XXXX/`:
   - `assets/base.mp4` (hardlink to the clean plate)
   - `index.html` (the composition)
   - `hyperframes.json`, `clipforge.json` (provenance)
3. Every overlay is HTML and driven by one custom `seek(t)` timeline:
   - hook with a pop or slide entrance and one accent word
   - word-timed caption groups with an active-word highlight
   - a thin progress bar
4. HyperFrames renders `render.mp4`; it moves to `out/<campaign>/clip_XXXX_motion.mp4`.
5. QC runs on the rendered file (`*.motion.qc.json`) and the DB stores `motion_path` +
   `motion_project`. Publishing or exporting the motion variant is blocked if QC fails.

The project stays editable: open `data/hyperframes/clip_XXXX/` in HyperFrames Studio or run
`npx hyperframes preview` there. Change the HTML, then re-render with
`npx hyperframes render . -o render.mp4`.

## Layout rules the composition follows

- Root composition is `data-width="1080"` `data-height="1920"`, duration = the clip's exact length.
- Every timed element is `class="clip"` with `data-start` + `data-duration` in seconds.
- The video keeps its sound with `data-has-audio="true"`; no extracted audio track.
- The hook and captions stay inside the 9:16 safe area (hook top 140 px, caption bottom 340 px).
- No CSS filters on footage, no network fetches, no timers, no `Math.random()`.
- One custom `{ seek }` timeline is registered as `window.__timelines["main"]`, so no GSAP CDN
  dependency and no license question.

## Free vs paid HyperFrames

`measure probe|cuts|events|look|ink|face` and local `render` are free and are what
`clipforge study` uses. `reverse start`, cloud render, and `templates` are HyperFrames Pro and are
**not** used by this repo. The reverse workflow here is ClipForge's own: measure the reference, write
a style DNA, and make an original clip. See `docs/REFERENCE_STUDY.md`.

## Telemetry

HyperFrames is telemetry-on by default. Every call from `clipforge.hyperframes` sets
`HYPERFRAMES_NO_TELEMETRY=1` and `DO_NOT_TRACK=1`, so the pipeline sends nothing. If you run
`npx hyperframes` yourself, disable it once:

```bash
npx hyperframes telemetry disable
```

## Recovering a failed render

```bash
npx hyperframes check --json      # lint + runtime + layout
npx hyperframes lint              # fast static check
npx hyperframes inspect           # visual layout across the timeline
```

Common causes: an element outside its `data-start`/`data-duration` window, a missing asset path
(must be relative, `assets/...`), or a timeline that throws before registration. The render log is
kept in the project folder when `--debug` is used.
