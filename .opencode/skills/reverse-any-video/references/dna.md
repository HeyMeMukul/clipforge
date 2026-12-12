# Style DNA schema

`data/references/<label>/style_dna.json` is written by `clipforge study`. Read it, then edit only
`analysis` and `recipe`.

## Measured blocks (do not edit)

```jsonc
{
  "label": "fast-confession",
  "source":  { "duration_s": 31.2, "width": 1080, "height": 1920, "fps": 30, "url": "..." },
  "format":  { "shots": 18, "cuts_per_10s": 5.4, "median_shot_s": 1.35,
               "first_3s": "2 cuts in the first 3s", "pacing": "fast",
               "shot_list": [ ... ], "cut_times": [ ... ] },
  "audio":   { "bpm": null, "onsets_per_10s": 9.2, "strong_onsets_per_10s": 3.1 },
  "text":    { "words_per_minute": 168, "first_sentence": "...", "excerpt": "..." },
  "visual":  { "palette": { "dominant": ["#..."], "accents": ["#..."] },
               "caption_band": { "bottom_vs_middle": 1.8,
                                 "caption_band_hypothesis": true },
               "look": { "luma": 72.1, "contrast": 38.4 } },
  "evidence": { ... }
}
```

These are measurements. Editing them makes the profile lie. Add observations to `analysis` instead.

## Editorial block

```jsonc
{
  "analysis": {
    "hook_archetype": "question | confession | negation | number | reaction | unknown",
    "opening_move": "one sentence grounded in the measurements",
    "pacing_read": "one sentence",
    "caption_style_guess": "likely treatment, or unknown",
    "layout_guess": "likely framing, or unknown",
    "retention_devices": ["up to 5"],
    "tone": "three adjectives grounded in the transcript",
    "packaging": { "title_style": "...", "text_density": "low|medium|high",
                   "emoji": "none|sparse|heavy" },
    "hypotheses": ["marked as hypothesis"],
    "unknowns": ["what the data cannot tell you"],
    "confidence": 0.0
  },
  "recipe": {
    "max_duration_s": 32,
    "min_duration_s": 16,
    "caption_size": 84,
    "hook_size": 96,
    "caption_uppercase": true,
    "reframe": "auto",
    "motion": {
      "accent": "#FFE600",
      "font": "Inter",
      "caption_size": 84,
      "hook_size": 96,
      "words_per_group": 2,
      "hook_animation": "pop",
      "progress_bar": true
    }
  }
}
```

`recipe.motion` is used by `clipforge motion`. The top-level recipe keys are used by the ffmpeg
renderer.

## Allowed values

| Key | Type | Bounds | Effect |
|---|---|---|---|
| `max_duration_s` | number | 8-60 | window target and hard cap |
| `min_duration_s` | number | 6-40 | rejects shorter windows |
| `caption_size` | int | 52-112 | ASS caption size |
| `hook_size` | int | 56-120 | ASS hook size; motion fallback |
| `caption_uppercase` | bool | - | caption case in both renderers |
| `reframe` | string | `auto`, `face`, `blur`, `center`, `split` | layout preference when the campaign is `auto` |
| `motion.accent` | `#RRGGBB` | - | hook word, active caption word, progress bar |
| `motion.font` | string | bundled fonts only | Inter, Montserrat, Outfit, Nunito, Oswald, League Gothic, Archivo Black, Space Mono, IBM Plex Mono, JetBrains Mono, Roboto, Poppins, Lato |
| `motion.caption_size` | int | 52-112 | HTML caption size |
| `motion.hook_size` | int | 56-120 | HTML hook cap |
| `motion.words_per_group` | int | 1-6 | HTML caption grouping |
| `motion.hook_animation` | string | `pop`, `slide`, `none` | entrance |
| `motion.progress_bar` | bool | - | thin top bar |

Unknown keys are dropped. Out-of-range values are clamped when applied, and `--validate` reports
them so the profile can be fixed at the source.

## Reading a profile quickly

```bash
.venv/bin/clipforge style <label>            # summary
.venv/bin/clipforge style <label> --json     # full DNA
.venv/bin/clipforge style <label> --validate # schema + bounds
.venv/bin/clipforge style                    # list all
```

## Campaign precedence

The campaign brief wins:

- explicit `reframe` on the campaign beats `recipe.reframe`;
- `hook_requirement` / `hook_keywords` still run after the style;
- `#ad` (paid) or no disclosure (organic) is still enforced;
- QC, duplicate check, and human review are unchanged.

If a style conflicts with the brief, drop the style key, not the brief.
