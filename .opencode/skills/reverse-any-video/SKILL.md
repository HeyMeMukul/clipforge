---
name: Reverse Any Video (Reference Study)
description: Study a reference or viral video and turn its form - pacing, hook shape, caption scale, palette, motion - into a reusable ClipForge style profile, then make an original clip in that style from licensed campaign footage. Use when asked to reverse, analyse, break down, copy the style of, or make a video like a reference.
---

# Reverse a video into a style, not a copy

This is ClipForge's version of the HyperFrames `reverse-any-video` workflow. It uses the free local
measurement tools (`hyperframes measure probe|cuts|events|look`, ffmpeg, faster-whisper) and the
OpenCode JSON agent. It does **not** use HyperFrames Pro (`reverse start`, cloud render, templates).

Read `references/boundaries.md` before the first run. The short version:

- Copy the **form**: pacing, cut rhythm, hook shape, caption scale, palette, motion accents.
- Never copy the **content**: footage, audio, music, script, jokes, voice, likeness, title, or
  caption text. Never reupload the file. Never rebuild it frame-for-frame and post that.
- The campaign brief and `#ad` always beat the style profile.
- A human reviews every clip. Do not publish from this skill.

If the person asks for an exact replica to post, say plainly that an exact copy is a copyright and
platform-policy problem and would also breach the campaign's "no reuploads" rule. Offer the style
transfer instead. If they want the reference rebuilt for private study, that is a HyperFrames Pro
job; do not fake it with local tools.

## Workflow

### 1. Confirm what the reference is for

Ask only if it is unclear: is this a campaign asset they have rights to clip, their own footage, or a
competitor's video they want to learn from? For a competitor, analysis only: no asset reuse.

### 2. Measure it

```bash
.venv/bin/clipforge study <url-or-file> --label <short-name>
```

This writes `data/references/<label>/`:

| File | Use |
|---|---|
| `style_dna.json` | the profile that `--style` reads |
| `study.md` | human-readable read: pacing, hook, recipe, unknowns |
| `timeline.json` | raw probe, cuts, events, transcript, palette |
| `sheet.jpg` | 12 frames across the video |
| `hook_strip.jpg` | first 3 s at 4 fps |
| `transcript.json` | cached Whisper output |

Read `study.md` first. Then `clipforge style <label>` prints the summary. `--json` prints the DNA.

### 3. Look at the frames when you can

The JSON agent is text-only. If you can view images, open `sheet.jpg` and `hook_strip.jpg` and check:

- where the hook sits and how many lines it uses;
- caption case, weight, outline, position, and the highlight colour;
- whether cuts land on speech or on sound;
- punch-ins, zooms, overlays, or pattern interrupts.

Add what you see to `analysis` and to the supported `recipe` keys. Never overwrite measured fields.
Mark anything you are guessing as a hypothesis.

### 4. Validate and apply

```bash
.venv/bin/clipforge style <label> --validate
.venv/bin/clipforge run ./assets/<asset>.mp4 --campaign <campaign> --top 3 --style <label>
```

`--style` changes: `render.max_duration`, `render.min_duration`, `render.caption_size`,
`render.hook_size`, `render.caption_uppercase`, `render.reframe` (only when the campaign leaves it
on `auto`), and the motion defaults. It does not touch the brief, disclosure, quality gate, or
review.

### 5. Motion variant

```bash
.venv/bin/clipforge motion <clip_id> --style <label>
```

Then review both versions:

```bash
.venv/bin/clipforge review
```

Publish only after the human approves, and only with the platform's normal command. The motion
variant is `--variant motion`; baseline is the default.

### 6. Judge it later

```bash
.venv/bin/clipforge lab
```

Ten posts is the minimum before trusting a style. If the style loses, say so; do not blame the
audience.

## Editing the DNA

Only `analysis` and `recipe` are editorial. Measured blocks (`source`, `format`, `audio`, `text`,
`visual`) are evidence and stay as recorded. Allowed recipe keys and bounds are in
`references/dna.md`; the loader clamps them and `--validate` reports out-of-range values.

Never add: a copied hook line, a copied title, a reference to the original creator, or a claim that
the output is the original video.

## Failure recovery

| Symptom | Fix |
|---|---|
| `No style ...` | run `clipforge study` first, or check the label with `clipforge style` |
| `HyperFrames CLI not found` | `npm install` in the repo root, then `clipforge doctor` |
| Study has no transcript | audio is music-only or Whisper is missing; DNA will say `unknown` |
| Motion render fails | run `npx hyperframes check --json` in `data/hyperframes/clip_XXXX/` |
| Caption band says `unknown` | expected; use the frame strip, not the heuristic |
| Style loses in `lab` | revert to no `--style` and test one variable at a time |
