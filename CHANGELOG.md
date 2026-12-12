# Changelog

All notable changes to ClipForge are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Public, MIT-licensed release of the full pipeline.
- `showcase/` with six real gaming Shorts produced by the pipeline.
- `docs/FAQ.md`, contribution and security guides, issue and PR templates,
  GitHub Actions syntax check.

### Fixed
- Thumbnail hook text stacked on top of the hook already burned into the clip.
  It is now anchored in the lower safe area, above the accent bar.

## [0.1.0] - 2026-11-25

### Added
- Ingest, word-level transcription (faster-whisper), audio + speech highlight
  ranking, and an LLM scoring pass over the top windows.
- Render pipeline: 1080x1920, automatic reframe (`center`, `face`, `split`,
  `blur`, `facecam`), karaoke word captions, hook burn-in, loudness normalisation,
  and a stacked story renderer for streamer clips.
- Thumbnail candidates, title/hook/description/hashtags via the agent bridge.
- Second-opinion audit (`post` / `fix` / `reject`) with a hard gate on publish.
- Local review UI with approve/reject/publish and keyboard shortcuts.
- YouTube Data API publisher with OAuth, scheduled publishing, and quota-aware
  daily limits; Instagram Reels adapter behind a flag.
- Durable SQLite publish queue (cron-safe, retry with backoff), manual
  export/attach bridge, analytics snapshots and a feature/outcome lab.
- Reference study (`study`, `style`) and HyperFrames motion variants.
- AI brain through OpenCode (`llm.mode: agent`) with a JSON-only agent that has
  every tool denied; optional OpenAI-compatible API mode.
