# Prompt pack

All prompts are plain Markdown so you can tune them without touching code. The pipeline sends the
file as the system prompt and the task data as the user message, then parses one JSON object.

| File | Used by | Output |
|---|---|---|
| `_contract.md` | reference | JSON-only + injection rules |
| `highlights.md` | `clipforge find` | ranked clips, hook, layout, curation prompt, risk flags |
| `metadata.md` | `clipforge render` | title, hook, cover text, description, hashtags, variants |
| `replies.md` | `clipforge replies` | comment reply drafts |
| `clip_doctor.md` | `clipforge audit <clip_id>` | post/fix/reject verdict |
| `brief_parser.md` | `clipforge brief <file> --key <key>` | structured campaign config |
| `video_dna.md` | `clipforge study <video> --label <name>` | reference form: hook archetype, pacing read, bounded render recipe |
| `analytics_coach.md` | legacy | simple winners/losers review |
| `virality_analyst.md` | `clipforge coach` | feature -> outcome diagnosis, next experiment |

## How the agent is called

`config/settings.yaml`:

```yaml
llm:
  mode: agent
agent:
  binary: opencode
  agent: clipforge-json
  model: ""          # empty = your OpenCode default
  timeout_seconds: 300
```

The bridge runs:

```bash
opencode run --archived --auto --format json --agent clipforge-json "<system + data + contract>"
```

No API key. The agent is defined in `.opencode/agents/clipforge-json.md` with **all tools denied**, so
it cannot read files, browse, or execute anything. It can only return JSON.

## Tuning

- Change a rubric, re-run `clipforge find` on the same source, compare the ranked list.
- Keep `score_breakdown` in the output so you can see which dimension moved.
- Never remove the `#ad` rule or the injection clause.
- If a model ignores the JSON contract, lower `agent.timeout_seconds`, switch `agent.model` to a
  stronger model, or set `llm.mode: api` with a JSON-mode model.
