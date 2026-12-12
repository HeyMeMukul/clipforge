# Security policy

## What counts as a vulnerability here

ClipForge runs locally, on your machine, with your files. The interesting
security surface is:

- **Credential handling.** OAuth tokens, API keys and cookies must never be
  written to a place that gets committed, logged, or included in an exported
  review pack.
- **Prompt injection through transcripts.** Whisper transcripts, comments and
  metadata are untrusted. The AI step must never be able to turn transcript text
  into file reads, shell commands, or uploads.
- **Shell and ffmpeg argument construction.** A crafted filename, title or
  transcript must not become arbitrary shell execution.
- **The local review server.** It binds to `127.0.0.1` and must not expose an
  unauthenticated mutation or upload endpoint beyond that interface.

## Reporting

Do not open a public issue for a vulnerability. Use GitHub's private reporting:

1. Go to the **Security** tab of the repository.
2. Click **Report a vulnerability**.
3. Include the affected file, a reproduction, and the impact.

If private reporting is unavailable, email the maintainer listed on the GitHub
profile with `SECURITY` in the subject.

You can expect an acknowledgement within a few days. Please give a reasonable
window to ship a fix before publishing details.

## Out of scope

- Bugs that require an already-compromised machine.
- Rate limits or policy decisions of YouTube, Instagram or any other platform.
- Anything that requires bypassing a platform's terms of service.
- The showcase media in `showcase/` (see `showcase/README.md` for rights).

## Good practice for users

- `.env`, `data/` and `out/` are gitignored. Keep it that way.
- Never commit `data/credentials/*.json`.
- Run `clipforge doctor` after upgrades; it reports whether a token is present
  and valid without printing it.
- Rotate any token that has been pasted into a chat, an issue, or a screenshot.
