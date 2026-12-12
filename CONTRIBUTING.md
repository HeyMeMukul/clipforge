# Contributing to ClipForge

Thanks for wanting to help. This project is MIT licensed and stays that way:
contributions are accepted under the same license.

## Good first issues

- A new caption style (word-by-word colours, karaoke highlight shapes).
- A publisher adapter that works with the official API of another platform.
- Better gaming highlight heuristics in `src/clipforge/highlights.py`.
- Documentation fixes: if a step in `docs/` needed guessing, it is a bug.
- Tests. There is a lot of room for unit tests around `quality.py`,
  `highlights.py`, `vtt.py`, `captions.py` and `features.py`.

## Ground rules

1. **No engagement automation.** No bots, view farms, follow/like loops, spam
   comments or anything that fakes reach. Pull requests that add these are
   rejected without discussion.
2. **No campaign-platform automation.** ClipForge does not scrape, call internal
   APIs of, or auto-submit to reward platforms. A human clicks submit.
3. **Keep the human gate.** Every clip is reviewed by a person before it is
   published. Do not add a "publish everything automatically" mode.
4. **Rights first.** Only process footage you own or are allowed to clip. Do not
   add scrapers for reuploaded content, leaked builds or other clippers' edits.
5. **No fake disclosures.** `#ad` is added only for paid promotion.

## Development setup

```bash
git clone https://github.com/HeyMeMukul/clipforge.git
cd clipforge
./scripts/setup.sh            # venv + deps + database
npm install                  # optional: HyperFrames motion + measurement
.venv/bin/clipforge doctor
.venv/bin/clipforge agent --check
```

You need Python 3.10+, `ffmpeg`/`ffprobe`, and Node 22+ for the optional motion
renderer. OpenCode is the default AI brain; an OpenAI-compatible API is optional.

## Making a change

1. Open an issue first for anything larger than a small fix, so we agree on the
   shape before you spend a weekend on it.
2. Branch from `main`: `git checkout -b feat/short-description`.
3. Keep the change focused. One idea per pull request.
4. Run a smoke test before pushing:

   ```bash
   .venv/bin/python -m compileall -q src scripts
   .venv/bin/clipforge doctor
   .venv/bin/clipforge run ./assets/your-test-clip.mp4 --campaign gaming --top 1
   .venv/bin/clipforge audit <clip_id>
   ```

5. Open the pull request and fill in the template. Say what you changed, why, and
   what you actually ran.

## Code style

- Python 3.10+, type hints where they help, `from __future__ import annotations`.
- Match the module you are editing. No new frameworks for small jobs.
- Prefer the standard library and existing dependencies over new ones.
- Keep the pipeline importable without a GPU: heavy imports go inside functions
  (see `transcribe.py` and `review_app.py`).

## Commit messages

Short imperative subject, then a body if the reason is not obvious:

```
fix: anchor thumbnail hooks below burned-in captions

The thumbnail text was drawn at y=210, which stacked it on top of the hook
already burned into the clip. Move it into the lower safe area.
```

## Reporting a bug

Use the bug template and include:

- the command you ran,
- `clipforge doctor` output,
- the full traceback or the `data/agent_tasks/*.stderr.txt` contents,
- source resolution, duration and format (never upload a source you do not own).

## Code of conduct

Participation is covered by [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
