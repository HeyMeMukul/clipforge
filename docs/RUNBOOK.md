# Runbook

## Daily loop (15-20 minutes of human time)

```bash
cd /path/to/clipforge
.venv/bin/clipforge status
```

1. **Pick one asset** from an active campaign brief and ingest it:

   ```bash
   .venv/bin/clipforge run ./assets/episode.mp4 --campaign scrubs-humorous --top 3
   ```

2. **Review** each clip:

   ```bash
   .venv/bin/clipforge review
   ```

   Watch it once. Run the 60-second checklist in `docs/FRAMEWORK.md`. Edit the hook/title if needed.
   Press `A` to approve (saves edits), `R` to reject, `P` to publish.

3. **Audit** anything you are unsure about:

   ```bash
   .venv/bin/clipforge audit <clip_id>
   ```

   It returns `post`, `fix`, or `reject` plus concrete fixes. The verdict is advisory; your 60-second
   gate is still the final call.

4. **Publish** from the UI or CLI:

   ```bash
   .venv/bin/clipforge publish <clip_id> --platform youtube
   .venv/bin/clipforge publish <clip_id> --platform instagram
   ```

   If YouTube forces the upload to private, use the manual bridge:

   ```bash
   .venv/bin/clipforge export <clip_id>
   # upload video.mp4 in YouTube Studio, then:
   .venv/bin/clipforge attach <clip_id> <youtube-url>
   ```

   See `docs/YOUTUBE_AUDIT.md`.

5. **Track** views and estimated earnings:

   ```bash
   .venv/bin/clipforge track
   ```

6. **Submit** to Vyro manually:

   ```bash
   .venv/bin/clipforge submit <post_id> --copy --open
   ```

   Paste the link, confirm `#ad`, click submit. Then record it:

   ```bash
   .venv/bin/clipforge submit <post_id> --record
   ```

7. **Comments** after the first hour:

   ```bash
   .venv/bin/clipforge replies <post_id>
   ```

## Weekly loop (30 minutes)

```bash
.venv/bin/clipforge track
.venv/bin/clipforge status
```

- Fill the campaign scorecard in `docs/FRAMEWORK.md`.
- Pick top 3 / bottom 3 posts, write one sentence of "why".
- Change exactly one variable next week.
- Stop producing for campaigns that are over ~70% spent.
- Check the Vyro board for new campaigns; move within 24 hours.
- Back up the database and configs (below).

## Command cheat sheet

| Goal | Command |
|---|---|
| Environment check | `clipforge doctor` |
| Ingest a URL | `clipforge ingest "https://..." --campaign scrubs-humorous` |
| Ingest a local file | `clipforge ingest ./assets/ep.mp4 --campaign scrubs-humorous` |
| Re-transcribe | `clipforge transcribe <source_id> --force` |
| Re-rank | `clipforge find <source_id> --top 10` |
| Render specific candidates | `clipforge render --candidate 12 --candidate 14` |
| Re-render with changes | `clipforge render --candidate 12 --force` |
| Preview the YouTube payload | `clipforge publish <clip_id> --dry-run --force` |
| Schedule a publish | `clipforge publish <clip_id> --schedule 2026-11-19T18:30:00Z` |
| Refresh views | `clipforge track` |
| Extract features | `clipforge features --all` |
| Feature vs outcome report | `clipforge lab` |
| Agent probe | `clipforge agent --check` |
| Second-opinion QC | `clipforge audit <clip_id>` |
| Parse a brief | `clipforge brief <file> --key <key>` |
| Weekly review | `clipforge coach` |
| Comment drafts | `clipforge replies <post_id>` |
| Send one reply | `clipforge replies <post_id> --send <comment_id>` |

## Agent mode (no API key)

The AI steps call your local OpenCode:

```bash
opencode run --agent clipforge-json --format json "<prompt>"
```

- Agent definition: `.opencode/agents/clipforge-json.md` (all tools denied).
- Settings: `config/settings.yaml` -> `llm.mode: agent`, `agent.model`, `agent.timeout_seconds`.
- Every call is logged to `data/agent_tasks/`: `.prompt.txt`, `.stdout.jsonl`, `.result.json`.
- One call is one task: ranking, metadata, reply drafts, audit, brief parse, coach.
- If a call fails, the pipeline falls back to heuristics where it can (ranking/metadata) and prints a
  warning. It does not silently publish.

Check it anytime:

```bash
.venv/bin/clipforge agent --check
```

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `open() got an unexpected keyword argument 'metadata_errors'` | PyAV 16+ removed a kwarg faster-whisper uses | `.venv/bin/pip install "av<16"` (already pinned in `pyproject.toml`) |
| `opencode binary not found` | binary not on PATH | install OpenCode, or set `agent.binary` to the absolute path |
| `AgentError: opencode exited ...` | OpenCode auth/model error, timeout, or provider outage | run `opencode run "say ok"` manually; check `opencode models`; raise `agent.timeout_seconds` |
| Agent returns prose, not JSON | weak model or prompt drift | set `agent.model` to a stronger JSON-capable model; keep `prompts/_contract.md` unchanged |
| Agent task hangs | model/provider slow | lower `agent.timeout_seconds`, or switch `llm.mode: off` for a heuristic-only run |
| `402 Insufficient balance` | the pinned model bills to OpenCode Models, not Go | set `agent.model` to `opencode-go/deepseek-v4.1-flash#max` (cost 0 on Go) or top up credits |
| Whisper is slow | `small` on CPU is roughly real-time | use `base` or `tiny` in `settings.yaml`, or set `device: cuda` + `compute_type: float16` (4 GB VRAM is tight) |
| YouTube upload is private | Cloud project has not passed the YouTube API compliance audit | request the audit, or publish manually until it clears; test with unlisted first |
| YouTube quota exceeded | 10,000 units/day; one upload = 1,600 | wait for the midnight PT reset; max ~6 uploads/day anyway |
| `ass` filter error / boxes instead of text | font missing | `sudo apt install fonts-dejavu` or set `render.caption_font` to an installed family |
| Render fails in `filter_complex` | project path contains `'`, `,`, or `:` | move the project to a plain path such as `~/clipforge` |
| "No clip passed the quality bar" | source is short or low speech density | use a longer asset, lower `quality.min_score`, or pass `--top 10` |
| QC fails "near-duplicate" | same window rendered twice | pick a different candidate; the check exists to prevent duplicate posts |
| QC fails "disclosure missing" | metadata lost `#ad` | edit the description in the review UI; the validator normally appends it |
| Instagram container error | expired token, personal account, or wrong video spec | refresh the long-lived token; account must be Business/Creator linked to a Page; MP4 H.264/AAC, 9:16, <90s |
| `avg_view_pct` is empty after `track` | YouTube Analytics API disabled, token missing the analytics scope, or data still processing | re-run `scripts/youtube_oauth.py`; enable YouTube Analytics API; wait 24-48h |
| `database is locked` | two writers at once | stop the review server before running long CLI jobs, or retry |
| Disk filling up | source VODs are large | delete `data/sources/<id>/source.mp4` after rendering; keep `transcript.json` |
| LLM returns invalid JSON (API mode) | model does not support JSON mode | switch to a JSON-capable model, or set `llm.mode: off` (heuristic fallback works) |
| No `#ad` in the description | LLM omission | already auto-appended; if you edit, keep it |

## Hardware notes

- 4 GB VRAM is enough for `small` Whisper on CPU, not for `large-v3` locally. Use CPU `int8`.
- Renders are 1080x1920, 30 fps, CRF 18, `veryfast`. A 30-45s clip takes seconds on 10 cores.
- Keep at least 20 GB free. One hour of 1080p source is roughly 2-4 GB.
- Do not run two renders in parallel on this machine; memory is the bottleneck.

## Backup and restore

```bash
mkdir -p backups
tar -czf backups/clipforge-$(date +%F).tgz data/clipforge.db config/
```

Credentials are sensitive. If you back up `data/credentials/`, encrypt the archive:

```bash
tar -czf - data/credentials | gpg -c > backups/credentials-$(date +%F).tgz.gpg
```

Restore: stop the app, unpack over the project, keep file ownership.

## Security

- `.env` and `data/credentials/` are gitignored. Never commit them.
- The review UI binds to `127.0.0.1` only. Do not expose it to the internet.
- Rotate the Google token by deleting `youtube_token.json` and re-running the OAuth script.
- Revoke leaked Meta tokens in the Meta developer console.

## Known limitations

- Face crop is a static median crop, not per-frame tracking. It is good for talking heads and
  webcam reactions; it is not a Hollywood reframe. Use `reframe: blur` for TV/film.
- One clip per candidate. No automatic A/B variants yet (different hooks on the same cut).
- TikTok publishing is not implemented; the API audit is the blocker.
- Vyro submission is intentionally manual.
- The LLM rubric is good, not omniscient. Your 60-second gate is still the final judge.
