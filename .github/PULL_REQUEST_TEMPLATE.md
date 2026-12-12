## What changed

<!-- One or two sentences. Link the issue if there is one. -->

## Why

<!-- The problem this solves. If it is a visual change, say what looked wrong. -->

## How I tested it

<!-- Real commands, not "it should work". -->

```bash
.venv/bin/python -m compileall -q src scripts
.venv/bin/clipforge doctor
.venv/bin/clipforge run <test-source> --campaign gaming --top 1
```

## Checklist

- [ ] The change is focused on one idea.
- [ ] I ran the pipeline end to end on footage I have the right to use.
- [ ] No tokens, `.env` contents, credentials or personal paths are included.
- [ ] No engagement automation and no campaign-platform automation was added.
- [ ] The human review gate is intact.
- [ ] Docs updated if behaviour or commands changed.

## Screenshots / clip frames

<!-- Optional. Before/after frames help a lot for render changes. -->
