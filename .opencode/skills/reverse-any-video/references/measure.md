# Measurement recipes

All commands run from the repo root. The CLI wrapper is in `src/clipforge/hyperframes.py`; these are
the raw commands for manual inspection.

## Probe: canvas and clock

```bash
npx hyperframes measure probe <video>
```

Key fields: `width`, `height`, `fps`, `duration`, `frames`, `audio`, `vfr`, `canvas`.

A 9:16 reference is not automatically 1080x1920. Keep its exact size for analysis; our renderer
always outputs 1080x1920.

## Cuts: the shot list

```bash
npx hyperframes measure cuts <video>
```

Key fields: `cuts[].t` / `frame` / `change`, `shots[].start/end/seconds`, `not_cuts`.

`not_cuts` is important: light flashes, whip pans, and fast moves are not cuts. Do not count them as
pacing. Jump cuts and punch-ins inside one take are included, which ffmpeg's scene score misses.

Derived metrics used by `clipforge study`:

- `cuts_per_10s = len(cuts) / duration * 10`
- `median_shot_s = median(shots.seconds)`
- `pacing = fast < 1.1s <= medium < 2.4s <= slow`
- `first_3s = count(cuts where 0 < t <= 3)`

## Events: sound and on-screen change

```bash
npx hyperframes measure events <video> --map
```

Key fields: `counts`, `sound.onsets` (count), `sound.strong_onsets` (times), `sound.bpm`,
`windows[].what`, `windows[].onsets`.

`--start` / `--end` cap the window. `clipforge study` caps sound analysis to the first 90 s when the
reference is longer than 2 minutes.

## Look: brightness floor

```bash
npx hyperframes measure look <video> --fps 1
```

Key fields: `luma`, `contrast`, `saturation`, `bw_share`, `warmth`. Use it to judge whether text
needs a dark scrim or a light outline; do not copy the grade blindly.

## Ink and frames

```bash
npx hyperframes measure ink <video> --at 2.5 --roi 0,80,1080,700
npx hyperframes measure frames <video> --range 0,90
```

`ink` returns bounds and line count in a region. On real footage it is noisy. Prefer the contact
sheet for a visual read.

## Contact sheets

`clipforge study` writes:

- `sheet.jpg` - 12 evenly spaced frames, tiled 4x3;
- `hook_strip.jpg` - first 3 s at 4 fps, tiled 4x3.

Manual versions:

```bash
ffmpeg -y -i ref.mp4 -vf "fps=1/3,scale=270:480,tile=4x3" -frames:v 1 sheet.jpg
ffmpeg -y -ss 0 -t 3 -i ref.mp4 -vf "fps=4,scale=270:480,tile=4x3" -frames:v 1 hook.jpg
```

## Caption-band activity

`clipforge study` samples the video at 4 fps, scales to 270x480, and compares mean absolute frame
differences in three bands:

- top 2-20%,
- middle 35-65%,
- bottom 68-95%.

`bottom_vs_middle >= 1.35` **and** `bottom.change_rate >= 0.25` sets
`caption_band_hypothesis: true`. Treat it as a lead, not a fact. Camera moves and cuts also raise the
bottom band.

## Fallbacks

If HyperFrames is missing, `study` falls back to ffprobe and ffmpeg scene detection
(`select='gt(scene,0.30)'`). The fallback misses jump cuts, so install HyperFrames for a real read:

```bash
npm install
npx hyperframes doctor
```
